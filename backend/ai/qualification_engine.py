def calculate_bidder_qualification(verification):

    results = verification.get(
        "verification_results", []
    )

    compliant = 0
    non_compliant = 0
    review = 0
    pending = 0

    for result in results:

        status = result.get("status")

        if status == "COMPLIANT":
            compliant += 1

        elif status == "NON_COMPLIANT":
            non_compliant += 1

        elif status == "REVIEW":
            review += 1

        elif status == "PENDING":
            pending += 1

    if non_compliant > 0:
        status = "NON_QUALIFIED"

    elif review > 0:
        status = "REVIEW_REQUIRED"

    elif pending > 0:
        status = "QUALIFIED_PENDING"

    else:
        status = "QUALIFIED"

    return {
        "qualification_status": status,
        "total_requirements": len(results),
        "compliant": compliant,
        "non_compliant": non_compliant,
        "review": review,
        "pending": pending
    }