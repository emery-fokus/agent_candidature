"""Chargement de la configuration depuis les variables d'environnement (.env)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


def _split_keywords(raw: str) -> list[str]:
    return [kw.strip() for kw in raw.split(",") if kw.strip()]


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(
            f"Variable d'environnement manquante : {name}. "
            "Copie .env.example vers .env et complète-le."
        )
    return value


@dataclass
class Config:
    anthropic_api_key: str
    claude_model: str
    claude_model_classification: str

    icloud_email: str
    icloud_app_password: str
    imap_host: str
    imap_folder: str

    google_service_account_file: str
    google_sheet_id: str
    google_sheet_tab: str

    keywords: list[str]
    allowed_region: str
    lookback_days: int

    cv_template_path: str
    output_dir: str
    state_db_path: str
    cv_section_profil: str
    cv_section_competences: str


def load_config() -> Config:
    return Config(
        anthropic_api_key=_require("ANTHROPIC_API_KEY"),
        claude_model=os.environ.get("CLAUDE_MODEL", "claude-sonnet-5"),
        claude_model_classification=os.environ.get(
            "CLAUDE_MODEL_CLASSIFICATION", "claude-haiku-4-5-20251001"
        ),
        icloud_email=_require("ICLOUD_EMAIL"),
        icloud_app_password=_require("ICLOUD_APP_PASSWORD"),
        imap_host=os.environ.get("IMAP_HOST", "imap.mail.me.com"),
        imap_folder=os.environ.get("IMAP_FOLDER", "INBOX"),
        google_service_account_file=_require("GOOGLE_SERVICE_ACCOUNT_FILE"),
        google_sheet_id=_require("GOOGLE_SHEET_ID"),
        google_sheet_tab=os.environ.get("GOOGLE_SHEET_TAB", "Candidatures"),
        keywords=_split_keywords(os.environ.get("RELEVANCE_KEYWORDS", "")),
        allowed_region=os.environ.get("ALLOWED_REGION", "Île-de-France"),
        lookback_days=int(os.environ.get("LOOKBACK_DAYS", "14")),
        cv_template_path=os.environ.get("CV_TEMPLATE_PATH", "cv_template/CV_Emery_Fokwang.docx"),
        output_dir=os.environ.get("OUTPUT_DIR", "output"),
        state_db_path=os.environ.get("STATE_DB_PATH", "data/state.sqlite3"),
        cv_section_profil=os.environ.get("CV_SECTION_PROFIL", "Profil"),
        cv_section_competences=os.environ.get("CV_SECTION_COMPETENCES", "Compétences"),
    )
