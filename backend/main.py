from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.openapi.utils import get_openapi
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Optional
from ai.qualification_engine import calculate_bidder_qualification
from ai.verification_engine import verify_bidder_documents
from ai.requirement_extractor import extract_requirements_with_ai
from ai.requirement_normalizer import normalize_requirements

import pymupdf
from docx import Document
import io
import os
import uuid
import json


# ============================================================
# APP
# ============================================================

app = FastAPI(
    title="SIH26100 Bid Compliance Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# IN-MEMORY DATABASE
# ============================================================
#
# Each tender is stored here while the backend is running.
#
# IMPORTANT:
# This is suitable for your SIH demo/project.
# Later you can replace this with SQLite/PostgreSQL.
#
# Structure:
#
# TENDERS = {
#     "TEN-1234": {
#         "tender_id": "...",
#         "filename": "...",
#         "pages": 5,
#         "category": "...",
#         "requirements": [...],
#         "text": "..."
#     }
# }
#

TENDERS = {}


# ============================================================
# HOME
# ============================================================

@app.get("/")
def home():
    return {
        "message": "SIH26100 Bid Compliance API is running",
        "tenders_available": len(TENDERS)
    }


# ============================================================
# DOCUMENT TEXT EXTRACTION
# ============================================================

def extract_document_text(contents: bytes, filename: str):

    extension = os.path.splitext(filename)[1].lower()

    # --------------------------------------------------------
    # PDF
    # --------------------------------------------------------

    if extension == ".pdf":

        document = pymupdf.open(
            stream=contents,
            filetype="pdf"
        )

        pages_text = []

        for page_number, page in enumerate(
            document,
            start=1
        ):

            page_text = page.get_text()

            pages_text.append(
                f"[PAGE {page_number}]\n{page_text}"
            )

        pages = len(document)

        document.close()

        return "\n\n".join(pages_text), pages

    # --------------------------------------------------------
    # TXT
    # --------------------------------------------------------

    elif extension == ".txt":

        text = contents.decode(
            "utf-8",
            errors="ignore"
        )

        return text, 1

    # --------------------------------------------------------
    # DOCX
    # --------------------------------------------------------

    elif extension == ".docx":

        document = Document(
            io.BytesIO(contents)
        )

        paragraphs = []

        for paragraph in document.paragraphs:

            if paragraph.text.strip():

                paragraphs.append(
                    paragraph.text
                )

        text = "\n".join(paragraphs)

        return text, 1

    # --------------------------------------------------------
    # UNSUPPORTED
    # --------------------------------------------------------

    else:

        raise ValueError(
            "Unsupported file type. "
            "Please upload PDF, TXT or DOCX."
        )


# ============================================================
# TENDER CLASSIFICATION
# ============================================================

def classify_tender(text: str):

    text_lower = text.lower()

    categories = {
        "Construction": [
            "construction",
            "building",
            "civil work",
            "road",
            "bridge",
            "infrastructure",
            "contractor"
        ],

        "IT & Software": [
            "software",
            "information technology",
            "it services",
            "application",
            "website",
            "cloud",
            "cyber security",
            "database"
        ],

        "Healthcare": [
            "hospital",
            "medical",
            "healthcare",
            "medicine",
            "clinical",
            "pharmaceutical"
        ],

        "Electrical": [
            "electrical",
            "transformer",
            "power supply",
            "wiring",
            "generator",
            "substation"
        ],

        "Mechanical": [
            "mechanical",
            "machine",
            "machinery",
            "equipment",
            "manufacturing"
        ],

        "Transportation": [
            "transport",
            "vehicle",
            "bus",
            "truck",
            "logistics",
            "fleet"
        ],

        "Consulting": [
            "consultancy",
            "consultant",
            "consulting",
            "advisory"
        ],

        "Security": [
            "security services",
            "security guard",
            "surveillance",
            "cctv",
            "protection"
        ]
    }

    scores = {}

    for category, keywords in categories.items():

        score = 0

        for keyword in keywords:

            if keyword in text_lower:
                score += 1

        scores[category] = score

    if not scores:
        return "General"

    best_category = max(
        scores,
        key=scores.get
    )

    if scores[best_category] == 0:
        return "General"

    return best_category


# ============================================================
# CREATE TENDER
# ============================================================

@app.post("/tenders")
async def create_tender(
    file: UploadFile = File(...)
):

    contents = await file.read()

    try:

        text, pages = extract_document_text(
            contents,
            file.filename
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    # --------------------------------------------------------
    # AI REQUIREMENTS
    # --------------------------------------------------------

    try:

        requirements = extract_requirements_with_ai(
            text
        )

        requirements = normalize_requirements(
            requirements
        )

    except Exception as error:

        print(
            "Requirement extraction error:",
            error
        )

        requirements = []

    # --------------------------------------------------------
    # CLASSIFICATION
    # --------------------------------------------------------

    category = classify_tender(text)

    # --------------------------------------------------------
    # TENDER ID
    # --------------------------------------------------------

    tender_id = (
        "TEN-" +
        str(uuid.uuid4())[:8].upper()
    )

    # --------------------------------------------------------
    # STORE TENDER
    # --------------------------------------------------------

    tender = {

        "tender_id": tender_id,

        "filename": file.filename,

        "pages": pages,

        "category": category,

        "requirements_found": len(
            requirements
        ),

        "requirements": requirements,

        "text": text
    }

    TENDERS[tender_id] = tender

    # --------------------------------------------------------
    # RESPONSE
    # --------------------------------------------------------

    return {
        "success": True,
        "message": "Tender added successfully",
        "tender": {
            "tender_id": tender_id,
            "filename": file.filename,
            "pages": pages,
            "category": category,
            "requirements_found": len(
                requirements
            ),
            "requirements": requirements
        }
    }


# ============================================================
# GET ALL TENDERS
# ============================================================

@app.get("/tenders")
def get_tenders(
    search: Optional[str] = None,
    category: Optional[str] = None
):

    tenders = list(
        TENDERS.values()
    )

    # --------------------------------------------------------
    # SEARCH
    # --------------------------------------------------------

    if search:

        search_lower = search.lower()

        tenders = [
            tender
            for tender in tenders

            if (
                search_lower
                in tender["filename"].lower()
            )
            or (
                search_lower
                in tender["category"].lower()
            )
            or (
                search_lower
                in tender["text"].lower()
            )
        ]

    # --------------------------------------------------------
    # CATEGORY FILTER
    # --------------------------------------------------------

    if category:

        category_lower = category.lower()

        tenders = [
            tender
            for tender in tenders

            if tender["category"].lower()
            == category_lower
        ]

    # --------------------------------------------------------
    # RETURN WITHOUT FULL TEXT
    # --------------------------------------------------------

    results = []

    for tender in tenders:

        results.append({

            "tender_id":
                tender["tender_id"],

            "filename":
                tender["filename"],

            "pages":
                tender["pages"],

            "category":
                tender["category"],

            "requirements_found":
                tender["requirements_found"]
        })

    return {

        "success": True,

        "count": len(results),

        "tenders": results
    }


# ============================================================
# GET SINGLE TENDER
# ============================================================

@app.get("/tenders/{tender_id}")
def get_tender(
    tender_id: str
):

    tender = TENDERS.get(
        tender_id
    )

    if not tender:

        raise HTTPException(
            status_code=404,
            detail="Tender not found"
        )

    return {

        "success": True,

        "tender": {
            "tender_id":
                tender["tender_id"],

            "filename":
                tender["filename"],

            "pages":
                tender["pages"],

            "category":
                tender["category"],

            "requirements_found":
                tender["requirements_found"],

            "requirements":
                tender["requirements"]
        }
    }


# ============================================================
# DELETE TENDER
# ============================================================

@app.delete("/tenders/{tender_id}")
def delete_tender(
    tender_id: str
):

    if tender_id not in TENDERS:

        raise HTTPException(
            status_code=404,
            detail="Tender not found"
        )

    del TENDERS[tender_id]

    return {

        "success": True,

        "message":
            "Tender deleted successfully"
    }


# ============================================================
# OLD UPLOAD TENDER ENDPOINT
# ============================================================
#
# Kept for compatibility with your existing frontend.
#
# This now ALSO stores the tender.
#

@app.post("/upload-tender")
async def upload_tender(
    file: UploadFile = File(...)
):

    contents = await file.read()

    try:

        text, pages = extract_document_text(
            contents,
            file.filename
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    # AI extraction

    try:

        requirements = extract_requirements_with_ai(
            text
        )

        requirements = normalize_requirements(
            requirements
        )

    except Exception:

        requirements = []

    category = classify_tender(
        text
    )

    tender_id = (
        "TEN-" +
        str(uuid.uuid4())[:8].upper()
    )

    TENDERS[tender_id] = {

        "tender_id": tender_id,

        "filename": file.filename,

        "pages": pages,

        "category": category,

        "requirements_found":
            len(requirements),

        "requirements":
            requirements,

        "text":
            text
    }

    return {

        "success": True,

        "tender_id":
            tender_id,

        "filename":
            file.filename,

        "pages":
            pages,

        "category":
            category,

        "requirements_found":
            len(requirements),

        "requirements":
            requirements,

        "text":
            text
    }


# ============================================================
# ANALYZE TENDER
# ============================================================

@app.post("/analyze-tender")
async def analyze_tender(
    file: UploadFile = File(...)
):

    contents = await file.read()

    text, pages = extract_document_text(
        contents,
        file.filename
    )

    requirements = (
        extract_requirements_with_ai(
            text
        )
    )

    requirements = (
        normalize_requirements(
            requirements
        )
    )

    category = classify_tender(
        text
    )

    return {

        "filename":
            file.filename,

        "pages":
            pages,

        "category":
            category,

        "requirements_found":
            len(requirements),

        "requirements":
            requirements
    }


# ============================================================
# UPLOAD BIDDER DOCUMENTS
# ============================================================

@app.post("/upload-bidder-documents")
async def upload_bidder_documents(
    files: List[UploadFile] = File(...)
):

    uploaded_documents = []

    for file in files:

        contents = await file.read()

        try:

            text, pages = (
                extract_document_text(
                    contents,
                    file.filename
                )
            )

            document_id = (
                "BID-" +
                str(uuid.uuid4())[:8].upper()
            )

            uploaded_documents.append({

                "document_id":
                    document_id,

                "filename":
                    file.filename,

                "pages":
                    pages,

                "text_extracted":
                    True,

                "text_length":
                    len(text),

                "text":
                    text
            })

        except ValueError as error:

            uploaded_documents.append({

                "filename":
                    file.filename,

                "text_extracted":
                    False,

                "error":
                    str(error)
            })

    return {

        "success": True,

        "documents_uploaded":
            len(uploaded_documents),

        "documents":
            uploaded_documents
    }


# ============================================================
# VERIFY BIDDER AGAINST SELECTED TENDER
# ============================================================

@app.post(
    "/tenders/{tender_id}/verify"
)
async def verify_tender_bidders(

    tender_id: str,

    bidder_files: List[UploadFile] = File(...)
):

    # --------------------------------------------------------
    # FIND TENDER
    # --------------------------------------------------------

    tender = TENDERS.get(
        tender_id
    )

    if not tender:

        raise HTTPException(
            status_code=404,
            detail="Tender not found"
        )

    requirements = (
        tender["requirements"]
    )

    # --------------------------------------------------------
    # EXTRACT BIDDER DOCUMENTS
    # --------------------------------------------------------

    documents = []

    for file in bidder_files:

        contents = await file.read()

        try:

            text, pages = (
                extract_document_text(
                    contents,
                    file.filename
                )
            )

            document = {

                "document_id":
                    "BID-" +
                    str(uuid.uuid4())[:8].upper(),

                "filename":
                    file.filename,

                "pages":
                    pages,

                "text":
                    text
            }

            documents.append(
                document
            )

        except ValueError as error:

            print(
                f"Skipping {file.filename}: "
                f"{error}"
            )

    # --------------------------------------------------------
    # VERIFY EACH BIDDER
    # --------------------------------------------------------

    bidder_results = []

    for document in documents:

        try:

            verification = (
                verify_bidder_documents(
                    requirements,
                    [document]
                )
            )

            qualification = (
                calculate_bidder_qualification(
                    verification
                )
            )

            bidder_results.append({

                "bidder": {

                    "document_id":
                        document["document_id"],

                    "filename":
                        document["filename"]
                },

                "qualification":
                    qualification,

                "verification":
                    verification
            })

        except Exception as error:

            print(
                "Bidder verification error:",
                error
            )

            bidder_results.append({

                "bidder": {

                    "document_id":
                        document["document_id"],

                    "filename":
                        document["filename"]
                },

                "qualification": {

                    "qualification_status":
                        "REVIEW_REQUIRED",

                    "total_requirements":
                        len(requirements),

                    "compliant":
                        0,

                    "non_compliant":
                        0,

                    "review":
                        0,

                    "pending":
                        len(requirements)
                },

                "verification": {

                    "verification_results":
                        []
                },

                "error":
                    str(error)
            })

    # --------------------------------------------------------
    # FINAL RESPONSE
    # --------------------------------------------------------

    return {

        "success":
            True,

        "tender": {

            "tender_id":
                tender["tender_id"],

            "filename":
                tender["filename"],

            "pages":
                tender["pages"],

            "category":
                tender["category"],

            "requirements_found":
                len(requirements),

            "requirements":
                requirements
        },

        "bidder_count":
            len(documents),

        "bidder_documents":
            documents,

        "bidder_results":
            bidder_results
    }


# ============================================================
# OLD VERIFY ENDPOINT
# ============================================================
#
# Kept so your old frontend does not immediately break.
#
# It accepts a tender file, creates a tender, then verifies
# bidders against it.
#

@app.post("/verify-bidder")
async def verify_bidder_old(

    tender_file: UploadFile = File(...),

    bidder_files: List[UploadFile] = File(...)
):

    contents = await tender_file.read()

    try:

        tender_text, tender_pages = (
            extract_document_text(
                contents,
                tender_file.filename
            )
        )

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    requirements = (
        extract_requirements_with_ai(
            tender_text
        )
    )

    requirements = (
        normalize_requirements(
            requirements
        )
    )

    category = classify_tender(
        tender_text
    )

    tender_id = (
        "TEN-" +
        str(uuid.uuid4())[:8].upper()
    )

    TENDERS[tender_id] = {

        "tender_id":
            tender_id,

        "filename":
            tender_file.filename,

        "pages":
            tender_pages,

        "category":
            category,

        "requirements_found":
            len(requirements),

        "requirements":
            requirements,

        "text":
            tender_text
    }

    # Now use the main verification logic

    documents = []

    for file in bidder_files:

        contents = await file.read()

        try:

            text, pages = (
                extract_document_text(
                    contents,
                    file.filename
                )
            )

            documents.append({

                "document_id":
                    "BID-" +
                    str(uuid.uuid4())[:8].upper(),

                "filename":
                    file.filename,

                "pages":
                    pages,

                "text":
                    text
            })

        except ValueError:

            continue

    bidder_results = []

    for document in documents:

        try:

            verification = (
                verify_bidder_documents(
                    requirements,
                    [document]
                )
            )

            qualification = (
                calculate_bidder_qualification(
                    verification
                )
            )

            bidder_results.append({

                "bidder": {

                    "document_id":
                        document["document_id"],

                    "filename":
                        document["filename"]
                },

                "qualification":
                    qualification,

                "verification":
                    verification
            })

        except Exception as error:

            bidder_results.append({

                "bidder": {

                    "document_id":
                        document["document_id"],

                    "filename":
                        document["filename"]
                },

                "qualification": {

                    "qualification_status":
                        "REVIEW_REQUIRED",

                    "total_requirements":
                        len(requirements),

                    "compliant":
                        0,

                    "non_compliant":
                        0,

                    "review":
                        0,

                    "pending":
                        len(requirements)
                },

                "verification": {

                    "verification_results":
                        []
                },

                "error":
                    str(error)
            })

    return {

        "success":
            True,

        "tender": {

            "tender_id":
                tender_id,

            "filename":
                tender_file.filename,

            "pages":
                tender_pages,

            "category":
                category,

            "requirements_found":
                len(requirements),

            "requirements":
                requirements
        },

        "bidder_count":
            len(documents),

        "bidder_documents":
            documents,

        "bidder_results":
            bidder_results
    }


# ============================================================
# CUSTOM OPENAPI
# ============================================================

def custom_openapi():

    if app.openapi_schema:
        return app.openapi_schema

    openapi_schema = get_openapi(

        title=app.title,

        version="1.0.0",

        description=(
            "SIH26100 Bid Compliance Platform"
        ),

        routes=app.routes,
    )

    def fix_file_schema(schema):

        if isinstance(schema, dict):

            if (
                schema.get("type") == "string"
                and schema.get(
                    "contentMediaType"
                )
            ):

                schema.pop(
                    "contentMediaType",
                    None
                )

                schema["format"] = "binary"

            for value in schema.values():

                fix_file_schema(value)

        elif isinstance(schema, list):

            for item in schema:

                fix_file_schema(item)

    fix_file_schema(
        openapi_schema
    )

    app.openapi_schema = (
        openapi_schema
    )

    return app.openapi_schema


app.openapi = custom_openapi