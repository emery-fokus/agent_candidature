"""Relie un mail (confirmation ou réponse d'entreprise) à une candidature existante."""
from __future__ import annotations

import sqlite3

import anthropic

import state_store

MATCH_TOOL = {
    "name": "pick_matching_application",
    "description": (
        "Choisit, parmi une liste de candidatures suivies, celle qui correspond au mail reçu. "
        "Les noms d'entreprise/poste peuvent varier légèrement entre l'offre initiale et ce mail "
        "(ex. plateforme de candidature différente, formulation différente) : juge sur le sens, "
        "pas sur une correspondance exacte du texte."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "application_id": {
                "type": ["integer", "null"],
                "description": "L'id de la candidature qui correspond, ou null si aucune ne correspond avec confiance.",
            },
            "reason": {"type": "string", "description": "Courte justification."},
        },
        "required": ["application_id", "reason"],
    },
}


def match_application(
    conn: sqlite3.Connection,
    client: anthropic.Anthropic,
    model: str,
    company_guess: str,
    role_guess: str,
    subject: str,
    body: str,
    statuses: list[str],
) -> sqlite3.Row | None:
    exact = state_store.find_existing_application(conn, company_guess, role_guess, statuses)
    if exact is not None:
        return exact

    candidates = state_store.find_candidate_applications(conn, statuses)
    if not candidates:
        return None

    candidates_text = "\n".join(
        f"- id={row['id']} | entreprise=\"{row['company']}\" | poste=\"{row['role']}\""
        for row in candidates
    )

    prompt = f"""Un mail a été reçu, probablement lié à une candidature déjà suivie.

Entreprise/poste devinés à partir du mail : "{company_guess}" / "{role_guess}"

Sujet du mail : {subject}
Extrait du mail :
{body[:3000]}

Candidatures actuellement suivies :
{candidates_text}

Quelle candidature correspond à ce mail ? Appelle pick_matching_application."""

    response = client.messages.create(
        model=model,
        max_tokens=512,
        tools=[MATCH_TOOL],
        tool_choice={"type": "tool", "name": "pick_matching_application"},
        messages=[{"role": "user", "content": prompt}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "pick_matching_application":
            app_id = block.input.get("application_id")
            if app_id is None:
                return None
            for row in candidates:
                if row["id"] == app_id:
                    return row
            return None

    return None
