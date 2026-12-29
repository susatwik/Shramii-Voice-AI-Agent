"""Auditable, customer-facing prompt catalog; no generated booking claims."""
import json
from pathlib import Path

REPLIES = json.loads((Path(__file__).parent / "data/responses.json").read_text(encoding="utf-8"))

def response_for(result):
    language = result.get("response_language", "en")
    catalog = REPLIES.get(language, REPLIES["en"])
    code = result.get("reason_code", result["disposition"])
    text = catalog.get(code, catalog["human"])
    rag = result.get("rag") or {}
    if rag.get("found"):
        text = rag.get("translations", {}).get(language, rag["answer"]) + " " + text
    details = result.get("details") or {}
    return {
        "language": language,
        "code": code,
        "text": text,
        "missing_fields": [key for key in ("appliance_problem", "address_landmark", "preferred_slot") if not details.get(key)] if code in ("missing_details", "known_faq") else [],
        "available_slots": sorted(set(result.get("available_slots", []))) if code == "slot_full" else [],
        "confirmed_slot": details.get("preferred_slot") if result["disposition"] in ("confirmed", "rescheduled") else None,
    }
