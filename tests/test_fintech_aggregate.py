from src.fintech_aggregate import risk_for


def test_review_policy_blocks_risk_sensitive_listing_language() -> None:
    assert risk_for("Instant approval with no checks") == "review"
    assert risk_for("Transparent payment reporting for merchants") == "normal"
