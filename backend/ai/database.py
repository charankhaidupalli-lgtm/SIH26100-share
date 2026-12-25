"""
Database layer — SQLite with tables for users, tenders, bids, and
verification results.
"""

import sqlite3
import os
from datetime import datetime

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "gem_platform.db",
)


def get_db():
    """Get a database connection with row factory."""

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Create all tables if they don't exist."""

    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('officer', 'bidder')),
            organization TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS tenders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_number TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT DEFAULT 'General',
            estimated_value REAL DEFAULT 0,
            emd_amount REAL DEFAULT 0,
            bid_opening_date TEXT NOT NULL,
            bid_closing_date TEXT NOT NULL,
            delivery_period TEXT DEFAULT '',
            status TEXT DEFAULT 'open' CHECK(status IN ('open', 'closed', 'awarded', 'cancelled')),
            created_by INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES users(id)
        );

        CREATE TABLE IF NOT EXISTS tender_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            file_content BLOB,
            extracted_text TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tender_id) REFERENCES tenders(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS bids (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id INTEGER NOT NULL,
            bidder_id INTEGER NOT NULL,
            status TEXT DEFAULT 'submitted' CHECK(status IN ('submitted', 'under_review', 'qualified', 'disqualified', 'withdrawn', 'awarded')),
            qualification_status TEXT DEFAULT 'PENDING',
            compliant_count INTEGER DEFAULT 0,
            non_compliant_count INTEGER DEFAULT 0,
            review_count INTEGER DEFAULT 0,
            pending_count INTEGER DEFAULT 0,
            total_requirements INTEGER DEFAULT 0,
            notes TEXT DEFAULT '',
            submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tender_id) REFERENCES tenders(id) ON DELETE CASCADE,
            FOREIGN KEY (bidder_id) REFERENCES users(id),
            UNIQUE(tender_id, bidder_id)
        );

        CREATE TABLE IF NOT EXISTS bid_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bid_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            file_content BLOB,
            extracted_text TEXT,
            uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bid_id) REFERENCES bids(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS requirements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tender_id INTEGER NOT NULL,
            req_id TEXT NOT NULL,
            category TEXT DEFAULT 'Other',
            requirement_text TEXT NOT NULL,
            mandatory INTEGER DEFAULT 1,
            conditions TEXT DEFAULT '[]',
            required_document TEXT,
            source_page INTEGER,
            evidence TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (tender_id) REFERENCES tenders(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS verification_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            bid_id INTEGER NOT NULL,
            requirement_db_id INTEGER NOT NULL,
            req_id TEXT NOT NULL,
            status TEXT DEFAULT 'PENDING',
            matched_document TEXT,
            evidence_found TEXT,
            confidence REAL DEFAULT 0.0,
            remarks TEXT DEFAULT '',
            verified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (bid_id) REFERENCES bids(id) ON DELETE CASCADE,
            FOREIGN KEY (requirement_db_id) REFERENCES requirements(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            tender_id INTEGER,
            bid_id INTEGER,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (tender_id) REFERENCES tenders(id),
            FOREIGN KEY (bid_id) REFERENCES bids(id)
        );

        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id INTEGER,
            details TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        );
    """)

    conn.commit()
    conn.close()


def seed_demo_data():
    """Create demo users if none exist."""

    conn = get_db()
    cursor = conn.cursor()

    # Check if users exist
    count = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    if count == 0:
        from passlib.context import CryptContext
        _pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

        # Demo Officer
        cursor.execute("""
            INSERT INTO users (username, email, password_hash, full_name, role, organization, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "officer1",
            "officer@oilindia.com",
            _pwd.hash("officer123"),
            "Rajesh Kumar",
            "officer",
            "Oil India Limited",
            "+91-9876543210",
        ))

        # Demo Bidder
        cursor.execute("""
            INSERT INTO users (username, email, password_hash, full_name, role, organization, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "bidder1",
            "contact@sunrisepaper.com",
            _pwd.hash("bidder123"),
            "Amit Sharma",
            "bidder",
            "Sunrise Paper Mart Pvt. Ltd.",
            "+91-9876543211",
        ))

        # Another Bidder
        cursor.execute("""
            INSERT INTO users (username, email, password_hash, full_name, role, organization, phone)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            "bidder2",
            "info@qualitypapers.com",
            _pwd.hash("bidder123"),
            "Priya Mehta",
            "bidder",
            "Quality Papers Ltd.",
            "+91-9876543212",
        ))

        # ---- Seed Tenders ----
        tender_count = cursor.execute("SELECT COUNT(*) FROM tenders").fetchone()[0]
        if tender_count == 0:
            cursor.execute("""
                INSERT INTO tenders (tender_number, title, description, category,
                    estimated_value, emd_amount, bid_opening_date, bid_closing_date,
                    delivery_period, status, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, ("GEM/2026/T/492762", "Supply of A4 Copier Paper (500 reams)",
                "Supply 500 reams of A4 copier paper to Oil India Ltd office in Duliajan, Assam.",
                "Office Supplies", 450000, 90000, "2026-09-10", "2026-09-30",
                "15 days from date of order", "open", 1))
            t1 = cursor.lastrowid

            cursor.execute("""
                INSERT INTO tenders (tender_number, title, description, category,
                    estimated_value, emd_amount, bid_opening_date, bid_closing_date,
                    delivery_period, status, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, ("GEM/2026/T/137144", "Bridge Construction near Guwahati",
                "Construction of a reinforced concrete bridge near Guwahati.",
                "Construction", 500000, 15000, "2026-09-15", "2026-09-28",
                "6 months from award", "open", 1))
            t2 = cursor.lastrowid

            cursor.execute("""
                INSERT INTO tenders (tender_number, title, description, category,
                    estimated_value, emd_amount, bid_opening_date, bid_closing_date,
                    delivery_period, status, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, ("GEM/2026/T/884521", "Procurement of 100 Desktop Computers",
                "Supply and installation of 100 desktop computers with monitors.",
                "IT Equipment", 1500000, 300000, "2026-09-20", "2026-10-15",
                "30 days from order", "open", 1))
            t3 = cursor.lastrowid

            cursor.execute("""
                INSERT INTO tenders (tender_number, title, description, category,
                    estimated_value, emd_amount, bid_opening_date, bid_closing_date,
                    delivery_period, status, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, ("GEM/2026/T/550100", "Supply of Premium Wines",
                "Procurement of premium wines for official government functions.",
                "General", 200000, 40000, "2026-09-01", "2026-10-01",
                "7 days delivery", "open", 1))
            t4 = cursor.lastrowid

            # Requirements for Tender 1
            for rid, cat, txt, mand, doc in [
                ("REQ-001", "Financial", "Annual turnover >= Rs. 50 lakhs in last 3 years", 1, "GST Returns, Audited Balance Sheets"),
                ("REQ-002", "Financial", "EMD of Rs. 90,000 via demand draft or online", 1, "EMD Receipt"),
                ("REQ-003", "Legal", "Valid GST registration with current returns filed", 1, "GST Certificate"),
                ("REQ-004", "Legal", "No active litigation or bankruptcy proceedings", 1, "Affidavit"),
                ("REQ-005", "Technical", "A4 210x297mm, 70-80 GSM, acid-free, whiteness > 90 ISO", 1, "Product Data Sheet"),
                ("REQ-006", "Technical", "Delivery within 15 days from purchase order", 1, "Delivery Schedule"),
                ("REQ-007", "Financial", "Payment terms: 30 days after delivery and acceptance", 0, ""),
                ("REQ-008", "Technical", "Minimum 1 year warranty on paper quality", 0, "Warranty Certificate"),
            ]:
                cursor.execute("INSERT INTO requirements (tender_id, req_id, category, requirement_text, mandatory, required_document) VALUES (?, ?, ?, ?, ?, ?)",
                    (t1, rid, cat, txt, mand, doc))

            # Requirements for Tender 2
            for rid, cat, txt, mand, doc in [
                ("REQ-101", "Technical", "Completed >= 2 bridge projects in last 5 years", 1, "Completion Certificates"),
                ("REQ-102", "Financial", "Annual turnover >= Rs. 2 crores", 1, "Audited Financials"),
                ("REQ-103", "Legal", "Valid contractor license from PWD", 1, "License Certificate"),
                ("REQ-104", "Technical", "ISO 9001:2015 certification", 0, "ISO Certificate"),
            ]:
                cursor.execute("INSERT INTO requirements (tender_id, req_id, category, requirement_text, mandatory, required_document) VALUES (?, ?, ?, ?, ?, ?)",
                    (t2, rid, cat, txt, mand, doc))

            # Requirements for Tender 3
            for rid, cat, txt, mand, doc in [
                ("REQ-201", "Technical", "Intel i5 12th gen or AMD Ryzen 5 equivalent processor", 1, "Processor Spec Sheet"),
                ("REQ-202", "Technical", "Minimum 8GB RAM and 256GB SSD per machine", 1, "Configuration Sheet"),
                ("REQ-203", "Financial", "EMD of Rs. 3,00,000 submitted", 1, "EMD Receipt"),
                ("REQ-204", "Technical", "3-year onsite warranty", 1, "Warranty Card"),
            ]:
                cursor.execute("INSERT INTO requirements (tender_id, req_id, category, requirement_text, mandatory, required_document) VALUES (?, ?, ?, ?, ?, ?)",
                    (t3, rid, cat, txt, mand, doc))

            # Bids
            cursor.execute("INSERT INTO bids (tender_id, bidder_id, status, qualification_status, compliant_count, non_compliant_count, review_count, pending_count, total_requirements, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (t1, 2, "qualified", "QUALIFIED", 18, 2, 1, 1, 22, "All mandatory requirements met."))
            b1 = cursor.lastrowid

            cursor.execute("INSERT INTO bids (tender_id, bidder_id, status, qualification_status, compliant_count, non_compliant_count, review_count, pending_count, total_requirements, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (t2, 3, "under_review", "REVIEW_REQUIRED", 8, 3, 2, 1, 14, "Some technical certifications pending."))
            b2 = cursor.lastrowid

            cursor.execute("INSERT INTO bids (tender_id, bidder_id, status, qualification_status, compliant_count, non_compliant_count, review_count, pending_count, total_requirements, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (t3, 2, "qualified", "QUALIFIED", 12, 0, 1, 0, 13, "Strong technical proposal."))
            b3 = cursor.lastrowid

            cursor.execute("INSERT INTO bids (tender_id, bidder_id, status, qualification_status, compliant_count, non_compliant_count, review_count, pending_count, total_requirements, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (t4, 3, "disqualified", "NON_QUALIFIED", 5, 6, 2, 0, 13, "Multiple non-compliances in financial docs."))
            b4 = cursor.lastrowid

            # Verification Results for Bid 1
            all_reqs = cursor.execute("SELECT id, req_id FROM requirements WHERE tender_id = ?", (t1,)).fetchall()
            vstatuses = ["COMPLIANT"] * 18 + ["NON_COMPLIANT"] * 2 + ["REVIEW_REQUIRED"] * 1 + ["PENDING"] * 1
            vremarks = ["Document verified", "GST returns current", "Turnover confirmed", "EMD received", "Specs met", "Missing cert", "Needs renewal", "Manual review needed", "Pending upload"]
            for i, req in enumerate(all_reqs):
                if i < len(vstatuses):
                    cursor.execute("INSERT INTO verification_results (bid_id, requirement_db_id, req_id, status, evidence_found, confidence, remarks) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (b1, req["id"], req["req_id"], vstatuses[i], "Document matched", round(0.85 + (i % 5) * 0.03, 2), vremarks[i % len(vremarks)]))

            # Verification Results for Bid 2
            all_reqs2 = cursor.execute("SELECT id, req_id FROM requirements WHERE tender_id = ?", (t2,)).fetchall()
            vstatuses2 = ["COMPLIANT"] * 8 + ["NON_COMPLIANT"] * 3 + ["REVIEW_REQUIRED"] * 2 + ["PENDING"] * 1
            for i, req in enumerate(all_reqs2):
                if i < len(vstatuses2):
                    cursor.execute("INSERT INTO verification_results (bid_id, requirement_db_id, req_id, status, evidence_found, confidence, remarks) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (b2, req["id"], req["req_id"], vstatuses2[i], "AI analysis", round(0.70 + (i % 5) * 0.05, 2), vremarks[i % len(vremarks)]))

            # Notifications
            cursor.execute("INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id) VALUES (?, ?, ?, ?, ?, ?)",
                (2, "bid_verified", "Verification Complete", "Your bid for Supply of A4 Copier Paper has been verified.", t1, b1))
            cursor.execute("INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id) VALUES (?, ?, ?, ?, ?, ?)",
                (1, "bid_received", "New Bid Received", "Amit Sharma submitted a bid for Supply of A4 Copier Paper.", t1, b1))
            cursor.execute("INSERT INTO notifications (user_id, type, title, message, tender_id, bid_id) VALUES (?, ?, ?, ?, ?, ?)",
                (1, "bid_received", "New Bid Received", "Priya Mehta submitted a bid for Bridge Construction.", t2, b2))

            # Audit Log
            cursor.execute("INSERT INTO audit_log (user_id, action, target_type, target_id, details) VALUES (?, ?, ?, ?, ?)",
                (1, "tender_created", "tender", t1, "Created tender Supply of A4 Copier Paper"))
            cursor.execute("INSERT INTO audit_log (user_id, action, target_type, target_id, details) VALUES (?, ?, ?, ?, ?)",
                (1, "tender_created", "tender", t2, "Created tender Bridge Construction near Guwahati"))
            cursor.execute("INSERT INTO audit_log (user_id, action, target_type, target_id, details) VALUES (?, ?, ?, ?, ?)",
                (1, "bid_qualified", "bid", b1, "Qualified bid by Amit Sharma"))

    conn.commit()
    conn.close()
