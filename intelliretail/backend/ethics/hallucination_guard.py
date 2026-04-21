from thefuzz import fuzz

MIN_RATIO = 60


def verify(response: str, chunks: list[str]) -> dict:
    """Check if every sentence in the response can be found in the source chunks."""
    sentences = [s.strip() for s in response.replace("?", ".").replace("!", ".").split(".") if len(s.strip()) > 15]
    if not sentences:
        return {"is_verified": True, "flagged_sentences": []}
    flagged = [s for s in sentences if not any(fuzz.partial_ratio(s.lower(), c.lower()) >= MIN_RATIO for c in chunks)]
    return {"is_verified": not flagged, "flagged_sentences": flagged}
