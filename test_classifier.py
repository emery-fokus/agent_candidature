"""Test manuel : envoie les mails fixtures à classifier.py et affiche le JSON obtenu.

Nécessite ANTHROPIC_API_KEY dans .env. Ne touche ni à l'IMAP, ni au Sheet, ni au CV
— sert uniquement à valider le prompt/schema de classification avec la vraie API.

Usage : python test_classifier.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

FIXTURES_DIR = Path(__file__).parent / "tests" / "fixtures"


def parse_fixture(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    header, body = text.split("\n\n", 1)
    subject, sender = "", ""
    for line in header.splitlines():
        if line.startswith("Subject:"):
            subject = line[len("Subject:") :].strip()
        elif line.startswith("From:"):
            sender = line[len("From:") :].strip()
    return {"subject": subject, "sender": sender, "body": body.strip()}


def main() -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not api_key:
        raise SystemExit(
            "ANTHROPIC_API_KEY manquant. Copie .env.example vers .env et renseigne au "
            "moins cette clé pour tester la classification."
        )
    model = os.environ.get("CLAUDE_MODEL_CLASSIFICATION", "claude-haiku-4-5-20251001")
    keywords = [kw.strip() for kw in os.environ.get(
        "RELEVANCE_KEYWORDS",
        "Data Analyst,Data Scientist,BI,IA,stage,alternance,data",
    ).split(",") if kw.strip()]
    allowed_region = os.environ.get("ALLOWED_REGION", "Île-de-France")

    client = anthropic.Anthropic(api_key=api_key)

    import classifier

    for fixture_path in sorted(FIXTURES_DIR.glob("*.txt")):
        fixture = parse_fixture(fixture_path)
        print(f"\n=== {fixture_path.name} ===")
        print(f"Subject: {fixture['subject']}")
        result = classifier.classify_email(
            client, model, fixture["subject"], fixture["sender"], fixture["body"],
            keywords, allowed_region,
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
