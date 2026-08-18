"""Journalisation des candidatures dans Google Sheets (compte de service)."""
from __future__ import annotations

import re

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
HEADER = ["Entreprise", "Poste", "Date", "Statut", "Lien offre", "CV adapté"]
STATUS_COLUMN = "D"


def get_service(config):
    creds = Credentials.from_service_account_file(config.google_service_account_file, scopes=SCOPES)
    return build("sheets", "v4", credentials=creds)


def ensure_header(service, sheet_id: str, tab: str) -> None:
    result = (
        service.spreadsheets()
        .values()
        .get(spreadsheetId=sheet_id, range=f"{tab}!A1:F1")
        .execute()
    )
    if not result.get("values"):
        service.spreadsheets().values().update(
            spreadsheetId=sheet_id,
            range=f"{tab}!A1:F1",
            valueInputOption="RAW",
            body={"values": [HEADER]},
        ).execute()


def append_row(service, sheet_id: str, tab: str, row: list[str]) -> int:
    """Ajoute une ligne et renvoie son numéro (1-indexed) dans la feuille."""
    result = (
        service.spreadsheets()
        .values()
        .append(
            spreadsheetId=sheet_id,
            range=f"{tab}!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": [row]},
        )
        .execute()
    )
    updated_range = result["updates"]["updatedRange"]
    match = re.search(r"!A(\d+)", updated_range)
    if not match:
        raise RuntimeError(f"Impossible de déterminer le numéro de ligne depuis : {updated_range}")
    return int(match.group(1))


def update_status(service, sheet_id: str, tab: str, row_number: int, status: str) -> None:
    service.spreadsheets().values().update(
        spreadsheetId=sheet_id,
        range=f"{tab}!{STATUS_COLUMN}{row_number}",
        valueInputOption="RAW",
        body={"values": [[status]]},
    ).execute()
