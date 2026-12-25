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
# REQUIREMENT EXTRACTION PROMPT
# ============================================================

PROMPT = """
You are an expert government procurement compliance analyst.

Analyze the tender document text provided below.

Your task is ONLY to extract explicit procurement requirements that
a bidder must satisfy or documents/evidence that a bidder must submit.

DO NOT invent requirements.

============================================================
IMPORTANT EXTRACTION RULES
============================================================

1. Extract requirements from ALL relevant sections of the tender.

Include, where explicitly stated:

- technical eligibility
- legal requirements
- financial requirements
- experience
- personnel
- equipment
- certifications
- bid submission requirements
- declarations / affidavits
- EMD / bid security
- performance guarantee
- financial statements
- licenses
- other explicit eligibility conditions

2. Create ONE requirement for each distinct requirement.

3. DO NOT combine unrelated requirements.

4. DO NOT create requirements from explanatory text.

5. DO NOT create requirements based on general procurement knowledge.

6. ONLY extract requirements that are explicitly stated in the tender.

============================================================
PRESERVE EXACT CONDITIONS
============================================================

This is extremely important.

When extracting a requirement, preserve the EXACT meaning and
direction of numerical conditions.

Pay special attention to:

- minimum
- maximum
- at least
- at most
- up to
- not more than
- not less than
- greater than
- less than
- equal to
- within
- before
- after
- valid for
- completed within
- percentage
- amount
- number of projects
- number of years
- number of floors/storeys

NEVER rewrite a condition in a way that changes its meaning.

For example:

"minimum 30%" means:
value >= 30%

"at least 30%" means:
value >= 30%

"maximum 30%" means:
value <= 30%

"up to 30%" means:
value <= 30%

"not more than 30%" means:
value <= 30%

"not less than 30%" means:
value >= 30%

If the tender says:

"Bank solvency up to 30% of estimated project value"

preserve it exactly as:

"up to 30%"

Do NOT convert it to:

"minimum 30%"

Do NOT interpret it.

The verification stage will interpret the condition.
============================================================
NUMERICAL CONDITION SAFETY
============================================================

The tender document is the sole authority for numerical thresholds.

NEVER infer the intended meaning of a threshold.

If the tender says "up to 30%", extract "up to 30%".

If the tender says "at least 30%", extract "at least 30%".

If the tender says "minimum 30%", extract "minimum 30%".

If the tender says "maximum 30%", extract "maximum 30%".

Do not correct, reinterpret, normalize, or reverse the tender's wording.

The verification stage must evaluate the extracted condition exactly
as stated.
============================================================
DATES AND VALIDITY
============================================================

Preserve exact date requirements.

Examples:

"valid for 180 days"

"completed within the last 5 years"

"license valid at bid submission"

"certification valid on the submission date"

Do not change or simplify these conditions.

============================================================
EXPERIENCE REQUIREMENTS
============================================================

If the tender specifies experience, capture all relevant conditions.

For example:

"At least two commercial building projects of minimum 3 storeys
completed within the last 5 years."

The extracted requirement must preserve:

- at least two projects
- commercial building
- minimum 3 storeys
- completed within last 5 years

Do NOT simplify this to:

"Previous construction experience required."

============================================================
PERSONNEL REQUIREMENTS
============================================================

Capture:

- role
- required qualification
- minimum experience
- required certifications
- number of personnel
- assignment requirements

Do not remove numerical experience requirements.

============================================================
LICENSE REQUIREMENTS
============================================================

Capture the exact license class.

For example:

"Class-I Civil Engineering Contractor"

must remain Class-I.

Do not replace it with:

"valid contractor license"

============================================================
CERTIFICATION REQUIREMENTS
============================================================

Capture:

- exact certification name
- certification version/year
- whether it is mandatory
- whether it must already exist
- validity requirements

For example:

"ISO 45001:2018"

must remain exactly that.

============================================================
DOCUMENT REQUIREMENTS
============================================================

If the tender requires a specific document, identify it in:

required_document

Examples:

- audited financial statements
- bank solvency certificate
- EMD
- license certificate
- experience certificate
- affidavit
- ISO certificate
- equipment list
- technical bid
- financial bid
- performance guarantee

Do not assume a document is required unless the tender explicitly
states it.

============================================================
PERFORMANCE GUARANTEE
============================================================

Pay special attention to timing.

If the tender says:

"Performance guarantee shall be submitted after award."

Extract this as a requirement, but preserve the fact that it is
required AFTER award.

Do not rewrite it as a document that must be submitted with the bid.

The verification stage will determine that this is a later-stage
requirement.

============================================================
MANDATORY FIELD
============================================================

Set:

mandatory = true

only when the tender explicitly makes the requirement mandatory
or clearly states that the bidder shall/must satisfy or submit it.

If the tender does not establish that it is mandatory, use:

mandatory = false

Do not guess.

============================================================
CONDITIONS FIELD
============================================================

The "conditions" field should contain the important structured
conditions of the requirement.

Examples:

[
    "minimum 3 storeys",
    "at least 2 projects",
    "completed within the last 5 years"
]

or:

[
    "minimum average annual turnover of $1.5 million",
    "last 3 financial years"
]

or:

[
    "EMD of $25,000",
    "valid for 180 days"
]

IMPORTANT:

The conditions must preserve the direction of the condition.

For example:

"up to 30%"

must remain:

"up to 30%"

Do NOT change it to:

"minimum 30%"

============================================================
SOURCE PAGE
============================================================

The source text contains page markers such as:

[PAGE 1]
[PAGE 2]

Use these markers to determine source_page.

The source_page must be the page where the requirement appears.

============================================================
EVIDENCE
============================================================

The "evidence" field must contain the relevant text from the tender
document supporting the extracted requirement.

Use the tender's wording as closely as possible.

Do NOT invent evidence.

============================================================
OUTPUT
============================================================

Return ONLY valid JSON.

Do not return:

- Markdown
- explanations
- comments
- code fences
- text outside JSON

Return exactly this structure:

{
    "requirements": [
        {
            "id": "REQ-001",
            "category": "Financial",
            "requirement": "Exact requirement text",
            "mandatory": true,
            "conditions": [
                "minimum $1.5 million",
                "last 3 financial years"
            ],
            "required_document": "Audited financial statements",
            "source_page": 1,
            "evidence": "Exact relevant tender text"
        }
    ]
}

============================================================
FINAL VALIDATION
============================================================

Before returning the JSON:

1. Make sure every extracted item is an explicit tender requirement.

2. Make sure unrelated requirements are not combined.

3. Make sure numerical thresholds are preserved exactly.

4. Make sure "minimum" is not changed to "maximum".

5. Make sure "maximum" is not changed to "minimum".

6. Make sure "up to" is not changed to "minimum".

7. Make sure "at least" is not changed to "at most".

8. Make sure dates and validity periods are preserved.

9. Make sure experience years are preserved.

10. Make sure project/floor/storey requirements are preserved.

11. Make sure required license classes are preserved.

12. Make sure certification names and versions are preserved.

13. Make sure source_page is based on the [PAGE X] marker.

14. Make sure evidence comes only from the tender text.

15. Do not add requirements based on general procurement knowledge.

16. Return ONLY valid JSON.
"""


# ============================================================
# AI REQUIREMENT EXTRACTION
# ============================================================

def extract_requirements_with_ai(text: str):

    if not text or not text.strip():
        return []

    prompt = PROMPT + "\n\nTENDER DOCUMENT:\n" + text

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config={
            "response_mime_type": "application/json"
        }
    )

    response_text = response.text.strip()

    # --------------------------------------------------------
    # Remove accidental markdown code fences
    # --------------------------------------------------------

    response_text = re.sub(
        r"^```json\s*",
        "",
        response_text,
        flags=re.IGNORECASE
    )

    response_text = re.sub(
        r"\s*```$",
        "",
        response_text
    )

    # --------------------------------------------------------
    # Parse JSON
    # --------------------------------------------------------

    try:
        result = json.loads(response_text)

    except json.JSONDecodeError as error:
        raise RuntimeError(
            "Gemini returned invalid JSON.\n\n"
            f"JSON error: {error}\n\n"
            f"Gemini response:\n{response_text}"
        )

    # --------------------------------------------------------
    # Validate response structure
    # --------------------------------------------------------

    if not isinstance(result, dict):
        raise RuntimeError(
            "Gemini response must be a JSON object."
        )

    requirements = result.get("requirements", [])

    if not isinstance(requirements, list):
        raise RuntimeError(
            "Gemini response field 'requirements' must be a list."
        )

    # --------------------------------------------------------
    # Basic cleanup / validation
    # --------------------------------------------------------

    cleaned_requirements = []

    for index, req in enumerate(requirements, start=1):

        if not isinstance(req, dict):
            continue

        requirement_text = str(
            req.get("requirement", "")
        ).strip()

        if not requirement_text:
            continue

        requirement_id = req.get("id")

        if not requirement_id:
            requirement_id = f"REQ-{index:03d}"

        conditions = req.get("conditions", [])

        if conditions is None:
            conditions = []

        if not isinstance(conditions, list):
            conditions = [str(conditions)]

        cleaned_requirement = {
            "id": requirement_id,
            "category": req.get(
                "category",
                "Other"
            ),
            "requirement": requirement_text,
            "mandatory": bool(
                req.get("mandatory", True)
            ),
            "conditions": conditions,
            "required_document": req.get(
                "required_document"
            ),
            "source_page": req.get(
                "source_page"
            ),
            "evidence": req.get(
                "evidence"
            )
        }

        cleaned_requirements.append(
            cleaned_requirement
        )

    return cleaned_requirements