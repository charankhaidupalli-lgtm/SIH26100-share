"""
GeM Bid Compliance Verification Platform — FastAPI Server

Roles:
  - Officer: Create tenders, view bidders, compliance reports
  - Bidder: Browse tenders, submit bids, view compliance status
"""

import json
import os
import secrets
from datetime import datetime, timedelta

from dotenv import load_dotenv
from fastapi import (
    FastAPI, File, Form, HTTPException, Request, UploadFile
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from passlib.context import CryptContext
from starlette.middleware.base import BaseHTTPMiddleware

from database import get_db, init_db, seed_demo_data
from document_reader import read_document
from qualification_engine import calculate_bidder_qualification
from requirement_extractor import extract_requirements_with_ai
from requirement_normalizer import normalize_requirements
from verification_engine import verify_bidder_documents

# ============================================================
# ENVIRONMENT
# ============================================================

load_dotenv()

# ============================================================
# APP
# ============================================================

app = FastAPI(
    title="GeM Bid Compliance Verification Platform",
    description="AI-powered GeM procurement compliance engine — SIH 2026",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# AUTH HELPERS
# ============================================================

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# In-memory session store (good enough for hackathon)
sessions = {}  # token -> {user_id, role, username, ...}


def create_session(user_id: int, role: str, username: str, full_name: str, organization: str):
    """Create a session token."""
    token = secrets.token_hex(32)
    sessions[token] = {
        "user_id": user_id,
        "role": role,
        "username": username,
        "full_name": full_name,
        "organization": organization,
    }
    return token


def get_current_user(request: Request):
    """Extract current user from session token."""
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    if not token:
        token = request.cookies.get("session_token", "")
    if token and token in sessions:
        return sessions[token]
    return None


def require_auth(request: Request):
    """Require authentication, raise 401 if not logged in."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_role(role: str):
    """Return a dependency that requires a specific role."""
    def dependency(request: Request):
        user = require_auth(request)
        if user["role"] != role:
            raise HTTPException(status_code=403, detail=f"Requires role: {role}")
        return user
    return dependency


# ============================================================
# INIT
# ============================================================

@app.on_event("startup")
async def startup():
    init_db()
    seed_demo_data()


# ============================================================
# STATIC FILES
# ============================================================

# Serve frontend
@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    index_path = os.path.join("static", "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>GeM BidVerify</h1><p>Frontend not found.</p>")


# ============================================================
# AUTH API
# ============================================================

@app.post("/api/auth/register")
async def register(
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    role: str = Form(...),
    organization: str = Form(""),
    phone: str = Form(""),
):
    if role not in ("officer", "bidder"):
        raise HTTPException(400, "Role must be 'officer' or 'bidder'")

    conn = get_db()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()

        if existing:
            raise HTTPException(400, "Username or email already exists")

        cursor = conn.execute("""
            INSERT INTO users (username, email, password_hash, full_name, role, organization, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (username, email, pwd_context.hash(password), full_name, role, organization, phone))

        conn.commit()
        user_id = cursor.lastrowid

        token = create_session(user_id, role, username, full_name, organization)

        return {"token": token, "user": {"id": user_id, "role": role, "username": username, "full_name": full_name}}
    finally:
        conn.close()


@app.post("/api/auth/login")
async def login(
    username: str = Form(...),
    password: str = Form(...),
):
    conn = get_db()
    try:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()

        if not user or not pwd_context.verify(password, user["password_hash"]):
            raise HTTPException(401, "Invalid username or password")

        token = create_session(
            user["id"], user["role"], user["username"],
            user["full_name"], user["organization"],
        )

        return {
            "token": token,
            "user": {
                "id": user["id"],
                "role": user["role"],
                "username": user["username"],
                "full_name": user["full_name"],
                "organization": user["organization"],
            },
        }
    finally:
        conn.close()


@app.get("/api/auth/me")
async def get_me(request: Request):
    user = get_current_user(request)
    if not user:
        raise HTTPException(401, "Not authenticated")
    return {"user": user}


# ============================================================
# TENDER API (Officer creates, Bidder browses)
# ============================================================

@app.post("/api/tenders")
async def create_tender(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    category: str = Form("General"),
    estimated_value: float = Form(0),
    emd_amount: float = Form(0),
    bid_opening_date: str = Form(...),
    bid_closing_date: str = Form(...),
    delivery_period: str = Form(""),
    tender_file: UploadFile = File(None),
):
    user = require_role("officer")(request)

    # Generate tender number
    now = datetime.now()
    tender_number = f"GEM/{now.year}/T/{secrets.randbelow(900000) + 100000}"

    conn = get_db()
    try:
        cursor = conn.execute("""
            INSERT INTO tenders (tender_number, title, description, category, estimated_value,
                emd_amount, bid_opening_date, bid_closing_date, delivery_period, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            tender_number, title, description, category, estimated_value,
            emd_amount, bid_opening_date, bid_closing_date, delivery_period,
            user["user_id"],
        ))

        tender_id = cursor.lastrowid

        # Process uploaded tender document
        if tender_file:
            content = await tender_file.read()
            text = read_document(tender_file.filename, content)

            conn.execute("""
                INSERT INTO tender_documents (tender_id, filename, file_content, extracted_text)
                VALUES (?, ?, ?, ?)
            """, (tender_id, tender_file.filename, content, text))

            # Extract requirements with AI
            try:
                requirements = extract_requirements_with_ai(text)
                normalized = normalize_requirements(requirements)

                for req in normalized:
                    conn.execute("""
                        INSERT INTO requirements (tender_id, req_id, category, requirement_text,
                            mandatory, conditions, required_document, source_page, evidence)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        tender_id, req["id"], req["category"], req["requirement"],
                        1 if req.get("mandatory") else 0,
                        json.dumps(req.get("conditions", [])),
                        req.get("required_document"),
                        req.get("source_page"),
                        req.get("evidence"),
                    ))
            except Exception as e:
                print(f"AI extraction failed: {e}")

        conn.commit()

        return {
            "tender_id": tender_id,
            "tender_number": tender_number,
            "message": "Tender created successfully",
        }
    finally:
        conn.close()


@app.get("/api/tenders")
async def list_tenders(request: Request, search: str = "", category: str = ""):
    user = get_current_user(request)

    # Build WHERE conditions
    conditions = []
    params = []

    if search:
        conditions.append("(t.title LIKE ? OR t.description LIKE ?)")
        params.extend([f"%{search}%", f"%{search}%"])

    if category:
        conditions.append("t.category = ?")
        params.append(category)

    where_clause = " AND ".join(conditions)
    if where_clause:
        where_clause = "AND " + where_clause

    conn = get_db()
    try:
        if user and user["role"] == "officer":
            # Officer sees only their own tenders
            sql = f"""
                SELECT t.*,
                    (SELECT COUNT(*) FROM bids WHERE tender_id = t.id) as bidder_count,
                    (SELECT COUNT(*) FROM requirements WHERE tender_id = t.id) as requirement_count,
                    u.full_name as creator_name
                FROM tenders t
                JOIN users u ON t.created_by = u.id
                WHERE t.created_by = ? {where_clause}
                ORDER BY t.created_at DESC
            """
            rows = conn.execute(sql, [user["user_id"]] + params).fetchall()
        elif user and user["role"] == "bidder":
            # Bidder sees all open tenders
            sql = f"""
                SELECT t.*,
                    (SELECT COUNT(*) FROM bids WHERE tender_id = t.id) as bidder_count,
                    (SELECT COUNT(*) FROM requirements WHERE tender_id = t.id) as requirement_count,
                    u.full_name as creator_name,
                    (SELECT COUNT(*) FROM bids WHERE tender_id = t.id AND bidder_id = ?) as user_has_bid
                FROM tenders t
                JOIN users u ON t.created_by = u.id
                WHERE t.status = 'open' {where_clause}
                ORDER BY t.created_at DESC
            """
            rows = conn.execute(sql, [user["user_id"]] + params).fetchall()
        else:
            rows = []

        return {"tenders": [dict(r) for r in rows]}
    finally:
        conn.close()


@app.get("/api/tenders/{tender_id}")
async def get_tender(tender_id: int, request: Request):
    user = require_auth(request)

    conn = get_db()
    try:
        tender = conn.execute("""
            SELECT t.*, u.full_name as creator_name,
                (SELECT COUNT(*) FROM bids WHERE tender_id = t.id) as bidder_count,
                (SELECT COUNT(*) FROM requirements WHERE tender_id = t.id) as requirement_count
            FROM tenders t
            JOIN users u ON t.created_by = u.id
            WHERE t.id = ?
        """, (tender_id,)).fetchone()

        if not tender:
            raise HTTPException(404, "Tender not found")

        # Access control
        if user["role"] == "officer" and tender["created_by"] != user["user_id"]:
            raise HTTPException(403, "You can only view your own tenders")

        # Get requirements
        requirements = conn.execute(
            "SELECT * FROM requirements WHERE tender_id = ? ORDER BY id",
            (tender_id,),
        ).fetchall()

        # Get bids (officer sees all, bidder sees only their own)
        if user["role"] == "officer":
            bids = conn.execute("""
                SELECT b.*, u.full_name as bidder_name, u.organization as bidder_org
                FROM bids b
                JOIN users u ON b.bidder_id = u.id
                WHERE b.tender_id = ?
                ORDER BY b.submitted_at DESC
            """, (tender_id,)).fetchall()
        else:
            bids = conn.execute("""
                SELECT b.*, u.full_name as bidder_name, u.organization as bidder_org
                FROM bids b
                JOIN users u ON b.bidder_id = u.id
                WHERE b.tender_id = ? AND b.bidder_id = ?
            """, (tender_id, user["user_id"])).fetchall()

        return {
            "tender": dict(tender),
            "requirements": [dict(r) for r in requirements],
            "bids": [dict(b) for b in bids],
        }
    finally:
        conn.close()


# ============================================================
# TENDER DOCUMENT VIEW API
# ============================================================

@app.get("/api/tenders/{tender_id}/document")
async def view_tender_document(tender_id: int, request: Request):
    """Allow bidders to view the tender document text."""
    user = require_auth(request)

    conn = get_db()
    try:
        tender = conn.execute(
            "SELECT id FROM tenders WHERE id = ?", (tender_id,)
        ).fetchone()
        if not tender:
            raise HTTPException(404, "Tender not found")

        doc = conn.execute(
            "SELECT filename, extracted_text FROM tender_documents WHERE tender_id = ?",
            (tender_id,),
        ).fetchone()

        if not doc:
            raise HTTPException(404, "No document uploaded for this tender")

        return {
            "tender_id": tender_id,
            "filename": doc["filename"],
            "content": doc["extracted_text"],
        }
    finally:
        conn.close()


# ============================================================
# BID API (Bidder submits, Officer views)
# ============================================================

@app.post("/api/tenders/{tender_id}/bids")
async def submit_bid(
    tender_id: int,
    request: Request,
    bidder_files: list[UploadFile] = File(...),
    notes: str = Form(""),
):
    user = require_role("bidder")(request)

    conn = get_db()
    try:
        # Check tender exists and is open
        tender = conn.execute(
            "SELECT * FROM tenders WHERE id = ? AND status = 'open'",
            (tender_id,),
        ).fetchone()

        if not tender:
            raise HTTPException(404, "Tender not found or not open")

        # Check if bidder already has a bid
        existing = conn.execute(
            "SELECT id FROM bids WHERE tender_id = ? AND bidder_id = ?",
            (tender_id, user["user_id"]),
        ).fetchone()

        if existing:
            raise HTTPException(400, "You have already submitted a bid for this tender. Withdraw first.")

        # Create bid
        cursor = conn.execute("""
            INSERT INTO bids (tender_id, bidder_id, notes)
            VALUES (?, ?, ?)
        """, (tender_id, user["user_id"], notes))

        bid_id = cursor.lastrowid

        # Process bidder documents
        all_bidder_text = ""
        for bf in bidder_files:
            content = await bf.read()
            text = read_document(bf.filename, content)

            conn.execute("""
                INSERT INTO bid_documents (bid_id, filename, file_content, extracted_text)
                VALUES (?, ?, ?, ?)
            """, (bid_id, bf.filename, content, text))

            all_bidder_text += f"\n\n===== DOCUMENT: {bf.filename} =====\n{text}"

        # Get tender requirements
        requirements = conn.execute(
            "SELECT * FROM requirements WHERE tender_id = ?",
            (tender_id,),
        ).fetchall()

        if not requirements:
            conn.commit()
            return {"bid_id": bid_id, "message": "Bid submitted (no requirements to verify against)"}

        # Build requirements list for AI verification
        req_list = []
        for r in requirements:
            req_list.append({
                "id": r["req_id"],
                "category": r["category"],
                "requirement": r["requirement_text"],
                "mandatory": bool(r["mandatory"]),
                "conditions": json.loads(r["conditions"]) if r["conditions"] else [],
                "required_document": r["required_document"],
                "source_page": r["source_page"],
                "evidence": r["evidence"],
            })

        # Build bidder documents for AI
        bidder_docs = [{"filename": bf.filename, "text": all_bidder_text} for bf in bidder_files]

        # Run AI verification
        try:
            verification = verify_bidder_documents(req_list, bidder_docs)
            qualification = calculate_bidder_qualification(verification)

            # Update bid with results
            conn.execute("""
                UPDATE bids SET
                    qualification_status = ?,
                    compliant_count = ?,
                    non_compliant_count = ?,
                    review_count = ?,
                    pending_count = ?,
                    total_requirements = ?,
                    status = 'under_review'
                WHERE id = ?
            """, (
                qualification["qualification_status"],
                qualification["compliant"],
                qualification["non_compliant"],
                qualification["review"],
                qualification["pending"],
                qualification["total_requirements"],
                bid_id,
            ))

            # Save individual verification results
            for result in verification.get("verification_results", []):
                # Find the requirement DB id
                req_db = conn.execute(
                    "SELECT id FROM requirements WHERE tender_id = ? AND req_id = ?",
                    (tender_id, result["requirement_id"]),
                ).fetchone()

                if req_db:
                    conn.execute("""
                        INSERT INTO verification_results
                            (bid_id, requirement_db_id, req_id, status, matched_document,
                             evidence_found, confidence, remarks)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        bid_id, req_db["id"], result["requirement_id"],
                        result["status"], result.get("matched_document"),
                        result.get("evidence_found"), result.get("confidence", 0),
                        result.get("remarks", ""),
                    ))

        except Exception as e:
            print(f"AI verification failed: {e}")
            conn.execute(
                "UPDATE bids SET status = 'submitted', notes = ? WHERE id = ?",
                (f"AI verification failed: {e}", bid_id),
            )

        conn.commit()

        return {
            "bid_id": bid_id,
            "qualification": qualification if 'qualification' in dir() else None,
            "message": "Bid submitted and verified",
        }
    finally:
        conn.close()


@app.get("/api/my-bids")
async def my_bids(request: Request):
    user = require_role("bidder")(request)

    conn = get_db()
    try:
        bids = conn.execute("""
            SELECT b.*, t.tender_number, t.title as tender_title, t.estimated_value
            FROM bids b
            JOIN tenders t ON b.tender_id = t.id
            WHERE b.bidder_id = ?
            ORDER BY b.submitted_at DESC
        """, (user["user_id"],)).fetchall()

        return {"bids": [dict(b) for b in bids]}
    finally:
        conn.close()


@app.get("/api/bids/{bid_id}/details")
async def get_bid_details(bid_id: int, request: Request):
    user = require_auth(request)

    conn = get_db()
    try:
        bid = conn.execute("""
            SELECT b.*, t.title as tender_title, t.tender_number, t.created_by,
                   t.status as tender_status,
                   u.full_name as bidder_name, u.organization as bidder_org
            FROM bids b
            JOIN tenders t ON b.tender_id = t.id
            JOIN users u ON b.bidder_id = u.id
            WHERE b.id = ?
        """, (bid_id,)).fetchone()

        if not bid:
            raise HTTPException(404, "Bid not found")

        # Access control
        if user["role"] == "officer" and bid["created_by"] != user["user_id"]:
            raise HTTPException(403, "Access denied")
        if user["role"] == "bidder" and bid["bidder_id"] != user["user_id"]:
            raise HTTPException(403, "Access denied")

        # Get verification results with requirement details
        results = conn.execute("""
            SELECT vr.*, r.requirement_text, r.category, r.mandatory
            FROM verification_results vr
            JOIN requirements r ON vr.requirement_db_id = r.id
            WHERE vr.bid_id = ?
            ORDER BY r.id
        """, (bid_id,)).fetchall()

        return {
            "bid": dict(bid),
            "verification_results": [dict(r) for r in results],
        }
    finally:
        conn.close()


@app.delete("/api/bids/{bid_id}")
async def withdraw_bid(bid_id: int, request: Request):
    user = require_role("bidder")(request)

    conn = get_db()
    try:
        bid = conn.execute(
            "SELECT * FROM bids WHERE id = ? AND bidder_id = ?",
            (bid_id, user["user_id"]),
        ).fetchone()

        if not bid:
            raise HTTPException(404, "Bid not found")

        conn.execute(
            "UPDATE bids SET status = 'withdrawn' WHERE id = ?",
            (bid_id,),
        )
        conn.commit()

        return {"message": "Bid withdrawn"}
    finally:
        conn.close()


# ============================================================
# OFFICER DASHBOARD API
# ============================================================

@app.get("/api/officer/dashboard")
async def officer_dashboard(request: Request, search: str = "", category: str = ""):
    user = require_role("officer")(request)

    conditions = ["t.created_by = ?"]
    params_list = [user["user_id"]]

    if search:
        conditions.append("(t.title LIKE ? OR t.description LIKE ?)")
        params_list.extend(["%" + search + "%", "%" + search + "%"])
    if category:
        conditions.append("t.category = ?")
        params_list.append(category)

    where_clause = " AND ".join(conditions)

    conn = get_db()
    try:
        sql = f"""
            SELECT t.*,
                (SELECT COUNT(*) FROM bids WHERE tender_id = t.id) as total_bids,
                (SELECT COUNT(*) FROM bids WHERE tender_id = t.id AND qualification_status = 'QUALIFIED') as qualified_bids,
                (SELECT COUNT(*) FROM bids WHERE tender_id = t.id AND qualification_status = 'NON_QUALIFIED') as non_qualified_bids,
                (SELECT COUNT(*) FROM bids WHERE tender_id = t.id AND qualification_status = 'REVIEW_REQUIRED') as review_bids,
                (SELECT COUNT(*) FROM requirements WHERE tender_id = t.id) as requirement_count
            FROM tenders t
            WHERE {where_clause} ORDER BY t.created_at DESC
        """
        tenders = conn.execute(sql, params_list).fetchall()

        return {"tenders": [dict(t) for t in tenders]}
    finally:
        conn.close()


@app.get("/api/officer/tenders/{tender_id}/bidders")
async def get_tender_bidders(tender_id: int, request: Request):
    user = require_role("officer")(request)

    conn = get_db()
    try:
        tender = conn.execute(
            "SELECT * FROM tenders WHERE id = ? AND created_by = ?",
            (tender_id, user["user_id"]),
        ).fetchone()

        if not tender:
            raise HTTPException(404, "Tender not found or access denied")

        bidders = conn.execute("""
            SELECT b.*, u.full_name as bidder_name, u.organization as bidder_org,
                u.email as bidder_email
            FROM bids b
            JOIN users u ON b.bidder_id = u.id
            WHERE b.tender_id = ?
            ORDER BY
                CASE b.qualification_status
                    WHEN 'QUALIFIED' THEN 1
                    WHEN 'REVIEW_REQUIRED' THEN 2
                    WHEN 'PENDING' THEN 3
                    WHEN 'NON_QUALIFIED' THEN 4
                END,
                b.compliant_count DESC
        """, (tender_id,)).fetchall()

        return {
            "tender": dict(tender),
            "bidders": [dict(b) for b in bidders],
        }
    finally:
        conn.close()


@app.put("/api/officer/bids/{bid_id}/status")
async def update_bid_status(bid_id: int, request: Request, status: str = Form(...)):
    user = require_role("officer")(request)

    if status not in ("qualified", "disqualified", "under_review"):
        raise HTTPException(400, "Invalid status")

    conn = get_db()
    try:
        bid = conn.execute("""
            SELECT b.*, t.created_by
            FROM bids b
            JOIN tenders t ON b.tender_id = t.id
            WHERE b.id = ?
        """, (bid_id,)).fetchone()

        if not bid or bid["created_by"] != user["user_id"]:
            raise HTTPException(404, "Bid not found or access denied")

        # Map status to qualification_status
        qual_map = {"qualified": "QUALIFIED", "disqualified": "NON_QUALIFIED", "under_review": "REVIEW_REQUIRED"}
        qual_status = qual_map.get(status, status.upper())

        conn.execute(
            "UPDATE bids SET status = ?, qualification_status = ? WHERE id = ?",
            (status, qual_status, bid_id),
        )

        # Get tender and bidder info for notification
        tender = conn.execute(
            "SELECT title, tender_number FROM tenders WHERE id = ?",
            (bid["tender_id"],),
        ).fetchone()
        bidder_user = conn.execute(
            "SELECT full_name FROM users WHERE id = ?",
            (bid["bidder_id"],),
        ).fetchone()

        # Send notification to bidder
        notif_title = f"Bid {status.title()}"
        notif_msg = f"Your bid for '{tender['title']}' ({tender['tender_number']}) has been {status} by the procurement officer."
        if status == "qualified":
            notif_msg += " You may now proceed with the next steps."
        elif status == "disqualified":
            notif_msg += " Please review the compliance report for details."

        conn.execute("""
            INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (bid["bidder_id"], f"bid_{status}", notif_title, notif_msg, bid["tender_id"], bid_id))

        # Audit log
        conn.execute("""
            INSERT INTO audit_log (user_id, action, target_type, target_id, details)
            VALUES (?, ?, ?, ?, ?)
        """, (user["user_id"], f"bid_{status}", "bid", bid_id,
               f"{status.title()} bid #{bid_id} for tender '{tender['title']}' by bidder {bidder_user['full_name']}"))

        conn.commit()

        return {"message": f"Bid status updated to {status}"}
    finally:
        conn.close()


# ============================================================
# AWARD BID (Officer awards tender to a qualified bidder)
# ============================================================

@app.post("/api/officer/bids/{bid_id}/award")
async def award_bid(bid_id: int, request: Request):
    user = require_role("officer")(request)

    conn = get_db()
    try:
        bid = conn.execute("""
            SELECT b.*, t.created_by, t.title as tender_title, t.tender_number, t.status as tender_status
            FROM bids b
            JOIN tenders t ON b.tender_id = t.id
            WHERE b.id = ?
        """, (bid_id,)).fetchone()

        if not bid or bid["created_by"] != user["user_id"]:
            raise HTTPException(404, "Bid not found or access denied")

        if bid["tender_status"] == "awarded":
            raise HTTPException(400, "Tender has already been awarded")

        if bid["status"] != "qualified" and bid["qualification_status"] != "QUALIFIED":
            raise HTTPException(400, "Only qualified bids can be awarded")

        # Award the bid
        conn.execute("UPDATE bids SET status = 'awarded' WHERE id = ?", (bid_id,))

        # Mark tender as awarded
        conn.execute("UPDATE tenders SET status = 'awarded' WHERE id = ?", (bid["tender_id"],))

        # Disqualify all other bids for this tender
        conn.execute("""
            UPDATE bids SET status = 'disqualified'
            WHERE tender_id = ? AND id != ? AND status NOT IN ('withdrawn')
        """, (bid["tender_id"], bid_id))

        # Notify the winning bidder
        conn.execute("""
            INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (bid["bidder_id"], "bid_awarded",
               "🎉 Bid Awarded!",
               f"Congratulations! Your bid for '{bid['tender_title']}' ({bid['tender_number']}) has been awarded by the procurement officer.",
               bid["tender_id"], bid_id))

        # Notify all losing bidders
        losing_bids = conn.execute("""
            SELECT bidder_id FROM bids WHERE tender_id = ? AND id != ? AND status != 'withdrawn'
        """, (bid["tender_id"], bid_id)).fetchall()

        for lb in losing_bids:
            conn.execute("""
                INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (lb["bidder_id"], "bid_not_awarded",
                   "Bid Not Selected",
                   f"Your bid for '{bid['tender_title']}' ({bid['tender_number']}) was not selected. The tender has been awarded to another bidder.",
                   bid["tender_id"], bid_id))

        # Audit log
        bidder_user = conn.execute(
            "SELECT full_name FROM users WHERE id = ?", (bid["bidder_id"],)
        ).fetchone()
        conn.execute("""
            INSERT INTO audit_log (user_id, action, target_type, target_id, details)
            VALUES (?, ?, ?, ?, ?)
        """, (user["user_id"], "tender_awarded", "bid", bid_id,
               f"Awarded tender '{bid['tender_title']}' to {bidder_user['full_name']}"))

        conn.commit()
        return {"message": f"Tender awarded to {bidder_user['full_name']}", "tender_status": "awarded"}
    finally:
        conn.close()


# ============================================================
# NOTIFICATIONS API
# ============================================================

@app.get("/api/notifications")
async def get_notifications(request: Request):
    user = require_auth(request)

    conn = get_db()
    try:
        notifs = conn.execute("""
            SELECT * FROM notifications WHERE user_id = ?
            ORDER BY created_at DESC LIMIT 50
        """, (user["user_id"],)).fetchall()

        unread = conn.execute("""
            SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0
        """, (user["user_id"],)).fetchone()[0]

        return {"notifications": [dict(n) for n in notifs], "unread_count": unread}
    finally:
        conn.close()


@app.post("/api/notifications/{notif_id}/read")
async def mark_notification_read(notif_id: int, request: Request):
    user = require_auth(request)

    conn = get_db()
    try:
        conn.execute("""
            UPDATE notifications SET is_read = 1 WHERE id = ? AND user_id = ?
        """, (notif_id, user["user_id"]))
        conn.commit()
        return {"message": "Notification marked as read"}
    finally:
        conn.close()


@app.post("/api/notifications/read-all")
async def mark_all_notifications_read(request: Request):
    user = require_auth(request)

    conn = get_db()
    try:
        conn.execute("""
            UPDATE notifications SET is_read = 1 WHERE user_id = ? AND is_read = 0
        """, (user["user_id"]))
        conn.commit()
        return {"message": "All notifications marked as read"}
    finally:
        conn.close()


# ============================================================
# AUDIT LOG API
# ============================================================

@app.get("/api/audit-log")
async def get_audit_log(request: Request):
    user = require_role("officer")(request)

    conn = get_db()
    try:
        logs = conn.execute("""
            SELECT al.*, u.full_name as user_name
            FROM audit_log al
            JOIN users u ON al.user_id = u.id
            ORDER BY al.created_at DESC LIMIT 100
        """).fetchall()

        return {"audit_log": [dict(l) for l in logs]}
    finally:
        conn.close()


# ============================================================
# HEALTH
# ============================================================

@app.get("/api/health")
async def health():
    gemini_key = os.getenv("GEMINI_API_KEY")
    return {"status": "ok", "gemini_configured": bool(gemini_key)}


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  GeM Bid Compliance Verification Platform")
    print(f"  Starting server on port {os.environ.get('PORT', 8000)}")
    print("=" * 60)
    uvicorn.run("app:app", host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), reload=False)
