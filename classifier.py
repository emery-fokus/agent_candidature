"""Classification + extraction structurée d'un mail via l'API Claude."""
from __future__ import annotations

import anthropic

USER_PROFILE = (
    "Emery Patrick Fokwang, étudiant en Data & IA (Bachelor à HETIC, Paris), "
    "basé en Île-de-France. Recherche un poste de Data Analyst : stage, "
    "alternance, ou poste junior."
)

CLASSIFY_TOOL = {
    "name": "classify_email",
    "description": (
        "Classifie un email reçu dans le cadre d'une recherche d'emploi et en "
        "extrait les informations structurées utiles au suivi de candidature."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "email_type": {
                "type": "string",
                "enum": [
                    "offre",
                    "confirmation_candidature",
                    "reponse_entreprise",
                    "non_pertinent",
                ],
                "description": (
                    "'offre' = alerte/annonce d'une offre d'emploi externe (LinkedIn, Indeed, "
                    "newsletter entreprise...). 'confirmation_candidature' = accusé de réception "
                    "d'une candidature déjà envoyée par l'utilisateur. 'reponse_entreprise' = "
                    "réponse directe d'une entreprise (refus ou invitation à un entretien). "
                    "'non_pertinent' = tout le reste (newsletter générique, spam, mail personnel...)."
                ),
            },
            "company": {"type": "string", "description": "Nom de l'entreprise, vide si inconnu."},
            "role": {"type": "string", "description": "Intitulé du poste, vide si inconnu."},
            "location": {"type": "string", "description": "Localisation de l'offre, vide si inconnue."},
            "offer_link": {"type": "string", "description": "URL vers l'offre/la candidature si présente, vide sinon."},
            "is_relevant": {
                "type": "boolean",
                "description": (
                    "Uniquement pour email_type='offre' : l'offre correspond-elle vraiment au "
                    "profil et aux objectifs de l'utilisateur (Data Analyst, stage/alternance/junior) ? "
                    "true/false sinon (non applicable)."
                ),
            },
            "relevance_reason": {
                "type": "string",
                "description": "Courte justification de la décision de pertinence (une phrase).",
            },
            "is_ile_de_france": {
                "type": "boolean",
                "description": "L'offre est-elle basée en Île-de-France (ou full remote) ? true/false sinon non applicable.",
            },
            "response_kind": {
                "type": "string",
                "enum": ["entretien", "refus", "aucun"],
                "description": "Uniquement pour email_type='reponse_entreprise' : nature de la réponse. 'aucun' sinon.",
            },
        },
        "required": [
            "email_type",
            "company",
            "role",
            "location",
            "offer_link",
            "is_relevant",
            "relevance_reason",
            "is_ile_de_france",
            "response_kind",
        ],
    },
}


def classify_email(
    client: anthropic.Anthropic,
    model: str,
    subject: str,
    sender: str,
    body: str,
    keywords: list[str],
    allowed_region: str,
) -> dict:
    keyword_list = ", ".join(keywords) if keywords else "(aucun mot-clé défini)"
    prompt = f"""Voici le profil de l'utilisateur :
{USER_PROFILE}

Mots-clés d'intérêt définis par l'utilisateur (signal de pertinence, mais ce n'est pas
une liste exhaustive — utilise ton jugement pour les cas ambigus qu'ils ne couvrent pas) :
{keyword_list}

Zone géographique acceptée pour les offres : {allowed_region} uniquement (le full remote compte comme accepté).

Voici un mail reçu dans la boîte mail de l'utilisateur. Analyse-le et appelle l'outil
classify_email avec les informations extraites.

De : {sender}
Sujet : {subject}

Corps du mail :
{body[:8000]}
"""

    response = client.messages.create(
        model=model,
        max_tokens=1024,
        tools=[CLASSIFY_TOOL],
        tool_choice={"type": "tool", "name": "classify_email"},
        messages=[{"role": "user", "content": prompt}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "classify_email":
            return block.input

    raise RuntimeError("Claude n'a pas renvoyé de classification structurée.")
