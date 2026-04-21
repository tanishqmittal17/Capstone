"""
This file scans user input for personal information (PII) and masks it before logging.
It connects to no other IntelliRetail files directly — it is called by orchestrator.py.
Uses the presidio-analyzer and presidio-anonymizer libraries.
"""

import re

try:
    from presidio_analyzer import AnalyzerEngine
    from presidio_anonymizer import AnonymizerEngine
    _analyzer_engine = AnalyzerEngine()
    _anonymizer_engine = AnonymizerEngine()
    _presidio_available = True
except ImportError:
    _analyzer_engine = None  # type: ignore
    _anonymizer_engine = None  # type: ignore
    _presidio_available = False

# Regex-based fallback patterns used when presidio is not installed
_PII_PATTERNS = [
    (re.compile(r'\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Z|a-z]{2,}\b'), 'EMAIL'),
    (re.compile(r'\b(?:\+?\d[\d\-\s]{7,}\d)\b'), 'PHONE'),
    (re.compile(r'\b(?:4[0-9]{12}(?:[0-9]{3})?|5[1-5][0-9]{14}|3[47][0-9]{13})\b'), 'CREDIT_CARD'),
]

# The personal information types we want to detect and mask.
PII_ENTITY_TYPES = ["EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD", "PERSON"]


# Detect all PII in the given text and return what was found.
def detect_pii_entities(text: str) -> list[dict]:
    """Run presidio analysis and return a list of detected entity info."""
    if _presidio_available:
        analysis_results = _analyzer_engine.analyze(text=text, entities=PII_ENTITY_TYPES, language="en")
        return [{"type": r.entity_type, "start": r.start, "end": r.end, "score": round(r.score, 2)} for r in analysis_results]
    # Regex fallback
    detected: list[dict] = []
    for pattern, label in _PII_PATTERNS:
        for m in pattern.finditer(text):
            detected.append({"type": label, "start": m.start(), "end": m.end(), "score": 0.8})
    return detected


# Replace detected PII with [MASKED] placeholders in the text.
def mask_pii_in_text(text: str, analysis_results: list) -> str:
    """Use presidio anonymizer (or regex fallback) to replace PII with [MASKED] tags."""
    if not analysis_results:
        return text
    if _presidio_available:
        raw_results = _analyzer_engine.analyze(text=text, entities=PII_ENTITY_TYPES, language="en")
        return _anonymizer_engine.anonymize(text=text, analyzer_results=raw_results).text
    # Regex fallback — replace from right-to-left to preserve offsets
    masked = text
    for pattern, _ in _PII_PATTERNS:
        masked = pattern.sub('[MASKED]', masked)
    return masked


# Main function: scan text and return both original and masked versions.
def scan_and_mask(text: str) -> dict:
    """
    Scan the text for PII. Return the original, the masked version,
    and a list of what was found.
    This is the main function called by orchestrator.py before logging.
    """
    detected_entities = detect_pii_entities(text)
    masked_text = mask_pii_in_text(text, detected_entities)
    pii_was_found = len(detected_entities) > 0

    return {
        "original": text,
        "masked": masked_text,
        "entities_found": detected_entities,
        "pii_detected": pii_was_found,
    }
