"""GeM Bid Compliance Verification Platform — CLI Entry Point

Run the full pipeline from the command line:

    python main.py --tender tender.pdf --bidder submission.pdf

Or launch the API server:

    python main.py --server
"""

import argparse
import json
import os
import sys

from dotenv import load_dotenv


def check_env():
    """Verify environment is configured."""

    load_dotenv()

    if not os.getenv("GEMINI_API_KEY"):
        print("❌ GEMINI_API_KEY not found in environment.")
        print("   Copy .env.example to .env and add your key.")
        sys.exit(1)


def run_pipeline(tender_path: str, bidder_paths: list[str]):
    """Run the full verification pipeline."""

    from document_reader import read_document
    from qualification_engine import calculate_bidder_qualification
    from requirement_extractor import extract_requirements_with_ai
    from requirement_normalizer import normalize_requirements
    from verification_engine import verify_bidder_documents

    # ---- Read tender ----
    print(f"\n📄 Reading tender: {tender_path}")

    with open(tender_path, "rb") as f:
        tender_text = read_document(tender_path, f.read())

    print(f"   Extracted {len(tender_text)} characters")

    # ---- Extract requirements ----
    print("\n🤖 Extracting requirements with AI...")

    requirements = extract_requirements_with_ai(tender_text)
    normalized = normalize_requirements(requirements)

    print(f"   Found {len(normalized)} requirements")

    # ---- Read bidder documents ----
    bidder_docs = []

    for path in bidder_paths:
        print(f"\n📄 Reading bidder doc: {path}")

        with open(path, "rb") as f:
            text = read_document(path, f.read())

        bidder_docs.append({
            "filename": os.path.basename(path),
            "text": text,
        })

        print(f"   Extracted {len(text)} characters")

    # ---- Verify ----
    print("\n🔍 Verifying bidder documents against requirements...")

    verification = verify_bidder_documents(normalized, bidder_docs)

    # ---- Qualify ----
    qualification = calculate_bidder_qualification(verification)

    # ---- Print results ----
    print("\n" + "=" * 60)
    print("  RESULTS")
    print("=" * 60)

    # Requirements summary
    print(f"\n📋 Requirements extracted: {len(normalized)}")

    for req in normalized:
        rid = req["id"]
        category = req.get("category", "Other")
        text = req.get("requirement", "")[:80]
        mandatory = "🔴" if req.get("mandatory") else "⚪"
        print(f"   {mandatory} {rid} [{category}] {text}...")

    # Verification results
    print("\n📊 Verification Results:")

    for result in verification.get("verification_results", []):
        rid = result["requirement_id"]
        status = result["status"]

        icon = {
            "COMPLIANT": "✅",
            "NON_COMPLIANT": "❌",
            "REVIEW": "⚠️",
            "PENDING": "⏳",
        }.get(status, "❓")

        confidence = result.get("confidence", 0)
        remarks = result.get("remarks", "")[:60]

        print(
            f"   {icon} {rid}: {status} "
            f"({confidence:.0%}) — {remarks}"
        )

    # Qualification
    print(f"\n🏁 Qualification Status: {qualification['qualification_status']}")
    print(f"   Total: {qualification['total_requirements']} requirements")
    print(f"   ✅ Compliant: {qualification['compliant']}")
    print(f"   ❌ Non-Compliant: {qualification['non_compliant']}")
    print(f"   ⚠️  Review: {qualification['review']}")
    print(f"   ⏳ Pending: {qualification['pending']}")

    # Save full results
    output_path = "results.json"

    full_results = {
        "requirements": normalized,
        "verification": verification,
        "qualification": qualification,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(full_results, f, indent=2, ensure_ascii=False)

    print(f"\n💾 Full results saved to {output_path}")


def run_server():
    """Launch the API server."""

    import uvicorn

    print("=" * 60)
    print("  🏛️  Tender Compliance Verification System")
    print("  Starting server at http://localhost:8000")
    print("=" * 60)

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )


def main():
    parser = argparse.ArgumentParser(
        description="GeM Bid Compliance Verification Platform — SIH 2026",
    )

    parser.add_argument(
        "--server",
        action="store_true",
        help="Launch the API server instead of CLI pipeline",
    )

    parser.add_argument(
        "--tender",
        type=str,
        help="Path to the tender document (PDF/TXT/MD)",
    )

    parser.add_argument(
        "--bidder",
        nargs="+",
        help="Path(s) to bidder document(s)",
    )

    args = parser.parse_args()

    check_env()

    if args.server:
        run_server()
    elif args.tender and args.bidder:
        run_pipeline(args.tender, args.bidder)
    else:
        parser.print_help()
        print("\nExamples:")
        print("  python main.py --server")
        print(
            "  python main.py --tender gem-tender.pdf "
            "--bidder bid-response.pdf certificates.pdf"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
