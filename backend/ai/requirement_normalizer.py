def normalize_requirements(requirements):
    normalized = []

    for req in requirements:
        requirement = req.get("requirement", "").strip()

        if not requirement:
            continue

        normalized.append({
            "id": req.get("id"),
            "category": req.get("category", "Other"),
            "requirement": requirement,
            "mandatory": bool(req.get("mandatory", True)),
            "conditions": req.get("conditions", []),
            "required_document": req.get("required_document"),
            "source_page": req.get("source_page"),
            "evidence": req.get("evidence"),
            "status": "PENDING",
            "verification": {
                "matched_document": None,
                "evidence_found": None,
                "confidence": None,
                "remarks": None
            }
        })

    return normalized