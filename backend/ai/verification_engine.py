import json
import os
import re

from dotenv import load_dotenv
from google import genai


# ============================================================
# ENVIRONMENT / GEMINI CLIENT
# ============================================================

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    raise RuntimeError("GEMINI_API_KEY was not found in .env")

client = genai.Client(api_key=api_key)


# ============================================================
# HELPERS
# ============================================================

def _clean_json_response(text: str) -> str:
    """
    Remove accidental Markdown code fences from Gemini response.
    """

    text = text.strip()

    text = re.sub(
        r"^```json\s*",
        "",
        text,
        flags=re.IGNORECASE
    )

    text = re.sub(
        r"\s*```$",
        "",
        text
    )

    return text.strip()


def _validate_result_structure(result, requirements):
    """
    Make sure Gemini returned exactly one verification result
    for every requirement.
    """

    if not isinstance(result, dict):
        raise RuntimeError(
            "Gemini verification response must be a JSON object."
        )

    results = result.get("verification_results")

    if not isinstance(results, list):
        raise RuntimeError(
            "Gemini response field 'verification_results' "
            "must be a list."
        )

    requirement_ids = {
        str(req.get("id"))
        for req in requirements
        if req.get("id")
    }

    valid_statuses = {
        "COMPLIANT",
        "NON_COMPLIANT",
        "REVIEW",
        "PENDING"
    }

    cleaned_results = []

    for item in results:

        if not isinstance(item, dict):
            continue

        requirement_id = str(
            item.get("requirement_id", "")
        ).strip()

        if not requirement_id:
            continue

        if requirement_id not in requirement_ids:
            continue

        status = str(
            item.get("status", "REVIEW")
        ).upper().strip()

        if status not in valid_statuses:
            status = "REVIEW"

        confidence = item.get("confidence", 0)

        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.0

        confidence = max(
            0.0,
            min(1.0, confidence)
        )

        cleaned_results.append({
            "requirement_id": requirement_id,
            "status": status,
            "matched_document": item.get(
                "matched_document"
            ),
            "evidence_found": item.get(
                "evidence_found"
            ),
            "confidence": confidence,
            "remarks": item.get(
                "remarks",
                ""
            )
        })

    # --------------------------------------------------------
    # Ensure every requirement has a result
    # --------------------------------------------------------

    existing_ids = {
        item["requirement_id"]
        for item in cleaned_results
    }

    for requirement in requirements:

        requirement_id = str(
            requirement.get("id", "")
        )

        if not requirement_id:
            continue

        if requirement_id not in existing_ids:

            cleaned_results.append({
                "requirement_id": requirement_id,
                "status": "REVIEW",
                "matched_document": None,
                "evidence_found": None,
                "confidence": 0.0,
                "remarks": (
                    "No verification result was returned "
                    "for this requirement."
                )
            })

    # --------------------------------------------------------
    # Preserve tender requirement order
    # --------------------------------------------------------

    order = {
        str(req.get("id")): index
        for index, req in enumerate(requirements)
    }

    cleaned_results.sort(
        key=lambda item: order.get(
            item["requirement_id"],
            999999
        )
    )

    return {
        "verification_results": cleaned_results
    }


# ============================================================
# MAIN VERIFICATION FUNCTION
# ============================================================

def verify_bidder_documents(requirements, documents):

    if not requirements:
        return {
            "verification_results": []
        }

    if not documents:
        return {
            "verification_results": [
                {
                    "requirement_id": req.get("id"),
                    "status": "REVIEW",
                    "matched_document": None,
                    "evidence_found": None,
                    "confidence": 0.0,
                    "remarks": (
                        "No bidder document was provided "
                        "for verification."
                    )
                }
                for req in requirements
            ]
        }

    # ========================================================
    # BUILD BIDDER DOCUMENT TEXT
    # ========================================================

    bidder_text = ""

    for document in documents:

        bidder_text += (
            f"\n\n===== DOCUMENT: "
            f"{document['filename']} =====\n"
        )

        bidder_text += document.get(
            "text",
            ""
        )

    # ========================================================
    # VERIFICATION PROMPT
    # ========================================================

    prompt = f"""
You are an AI government procurement compliance verification engine.

Your task is to verify ONE bidder against the supplied tender
requirements.

You must verify EVERY requirement individually.

============================================================
CORE RULE
============================================================

Use ONLY:

1. The supplied tender requirements
2. The supplied bidder documents

Do NOT use outside knowledge.

Do NOT invent evidence.

Do NOT assume missing documents exist.

Do NOT use evidence from another bidder.

============================================================
STATUS DEFINITIONS
============================================================

Use exactly one of these statuses:

COMPLIANT
NON_COMPLIANT
REVIEW
PENDING

------------------------------------------------------------
COMPLIANT
------------------------------------------------------------

Use COMPLIANT only when the bidder document clearly proves
that the bidder satisfies the requirement.

------------------------------------------------------------
NON_COMPLIANT
------------------------------------------------------------

Use NON_COMPLIANT only when the bidder document contains
explicit evidence that the bidder fails the requirement.

Examples:

Requirement:
minimum 8 years experience

Bidder:
4 years experience

Result:

NON_COMPLIANT

------------------------------------------------------------
REVIEW
------------------------------------------------------------

Use REVIEW when:

- required evidence is missing
- evidence is incomplete
- evidence is ambiguous
- document validity cannot be established
- manual verification is required

Missing evidence does NOT automatically mean NON_COMPLIANT.

------------------------------------------------------------
PENDING
------------------------------------------------------------

Use PENDING when the requirement is explicitly intended
to be fulfilled at a later stage.

Example:

"Performance guarantee shall be submitted upon award."

If evaluating the bid submission itself:

PENDING

============================================================
NUMERICAL CONDITIONS
============================================================

Pay extremely close attention to the exact wording contained
in the tender requirement.

Do NOT change:

minimum
maximum
at least
at most
up to
not less than
not more than
greater than
less than
equal to

The direction of the condition MUST be preserved.

============================================================
IMPORTANT PERCENTAGE RULE
============================================================

Evaluate the percentage according to the ACTUAL requirement
provided in the TENDER REQUIREMENTS section.

Examples:

"minimum 30%"
    36% satisfies the requirement.

"at least 30%"
    36% satisfies the requirement.

"maximum 30%"
    36% does NOT satisfy the requirement.

"at most 30%"
    36% does NOT satisfy the requirement.

"up to 30%"
    36% does NOT satisfy the requirement.

Do NOT reinterpret the wording.

============================================================
EXAMPLE: TURNOVER
============================================================

Requirement:

minimum average annual turnover of $1.5 Million

Bidder:

average annual turnover = $2.1 Million

Result:

COMPLIANT

============================================================
EXAMPLE: PROJECT EXPERIENCE
============================================================

Requirement:

at least two similar commercial building projects
minimum 3 storeys
within the last 5 years

Bidder:

Project 1 = G+5 Commercial Building, 2024

Project 2 = G+3 Commercial Building, 2023

Result:

COMPLIANT

============================================================
EXAMPLE: LICENSE
============================================================

Requirement:

Class-I Civil Engineering contractor license

Bidder:

Class-I Civil Engineering contractor

Result:

COMPLIANT

Bidder:

Class-II Civil Engineering contractor

Result:

NON_COMPLIANT

============================================================
EXAMPLE: PROJECT MANAGER
============================================================

Requirement:

Project Manager minimum 8 years experience

Bidder:

Project Manager has 11 years experience

Result:

COMPLIANT

Bidder:

Project Manager has 4 years experience

Result:

NON_COMPLIANT

============================================================
EXAMPLE: MISSING EQUIPMENT LIST
============================================================

Requirement:

List of owned/leased heavy machinery

Bidder:

No machinery list is present.

Result:

REVIEW

Reason:

The bidder may possess machinery, but the supplied document
does not prove it.

============================================================
EXAMPLE: PERFORMANCE GUARANTEE
============================================================

Requirement:

Performance Guarantee of 5% of total contract value
to be submitted upon award.

Bidder:

No performance guarantee is present in the bid package.

Result:

PENDING

Reason:

The tender explicitly requires it after award.

============================================================
EVIDENCE RULE
============================================================

The "evidence_found" field MUST contain only evidence that
actually appears in the bidder document.

Never fabricate evidence.

If no evidence exists:

"evidence_found": null

============================================================
MATCHED DOCUMENT
============================================================

matched_document must be the filename of the bidder document
where the evidence was found.

If no evidence exists:

matched_document = null

============================================================
CONFIDENCE
============================================================

Use a value between 0 and 1.

Examples:

1.0
    Very clear evidence.

0.95
    Strong evidence.

0.80
    Mostly clear but some verification required.

0.50
    Ambiguous or incomplete.

0.0
    No evidence.

============================================================
REMARKS
============================================================

Keep remarks short and factual.

Do NOT make an overall award decision.

Only explain the individual requirement result.

============================================================
TENDER REQUIREMENTS
============================================================

{json.dumps(requirements, indent=2)}

============================================================
BIDDER DOCUMENTS
============================================================

{bidder_text}

============================================================
OUTPUT
============================================================

Return ONLY valid JSON.

Return exactly:

{{
    "verification_results": [
        {{
            "requirement_id": "REQ-001",
            "status": "COMPLIANT",
            "matched_document": "Bidder_Submission_Package.pdf",
            "evidence_found": "Exact evidence from bidder document",
            "confidence": 0.95,
            "remarks": "Short factual explanation"
        }}
    ]
}}

There MUST be exactly one result for every tender requirement.

Valid statuses:

COMPLIANT
NON_COMPLIANT
REVIEW
PENDING
"""

    # ========================================================
    # CALL GEMINI
    # ========================================================

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={
            "response_mime_type": "application/json"
        }
    )

    response_text = response.text.strip()

    # ========================================================
    # CLEAN RESPONSE
    # ========================================================

    response_text = _clean_json_response(
        response_text
    )

    # ========================================================
    # PARSE JSON
    # ========================================================

    try:

        result = json.loads(
            response_text
        )

    except json.JSONDecodeError as error:

        raise RuntimeError(
            "Gemini returned invalid JSON.\n\n"
            f"JSON error: {error}\n\n"
            f"Gemini response:\n{response_text}"
        )

    # ========================================================
    # VALIDATE / CLEAN RESULT
    # ========================================================

    return _validate_result_structure(
        result,
        requirements
    )