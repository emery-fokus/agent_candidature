"""Orchestrateur : un cycle = relève les mails, classifie, met à jour CV + Sheet."""
from __future__ import annotations

import sys
from datetime import date

import anthropic

import classifier
import cv_adapter
import mail_client
import matcher
import sheets_client
import state_store
from config import load_config

# Les sujets de mail peuvent contenir n'importe quel caractère Unicode (emoji compris) ;
# la console Windows par défaut (cp1252) ne les affiche pas et lève une exception fatale.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

OFFER_STATUSES = ["offre repérée"]
CONFIRMATION_STATUSES = ["offre repérée"]
RESPONSE_STATUSES = ["offre repérée", "postulé"]


def handle_offer(cfg, conn, sheets, claude, email, result) -> None:
    company, role = result.get("company", ""), result.get("role", "")

    if not result.get("is_relevant"):
        print(f"  -> non pertinent ({result.get('relevance_reason', '?')}), ignoré")
        return
    if not result.get("is_ile_de_france"):
        print(f"  -> hors zone ({result.get('location', '?')}), ignoré")
        return
    if not company or not role:
        print("  -> entreprise/poste non identifiés, ignoré")
        return

    if state_store.find_existing_application(conn, company, role, OFFER_STATUSES + CONFIRMATION_STATUSES + ["entretien", "refus"]):
        print(f"  -> doublon détecté pour {company} / {role}, ignoré")
        return

    base_summary = cv_adapter.get_base_summary(cfg)
    generated = cv_adapter.generate_cv_content(
        claude, cfg.claude_model, company, role, email.body, base_summary
    )
    cv_path = cv_adapter.adapt_cv(cfg, company, role, generated)

    row = [company, role, date.today().isoformat(), "offre repérée", result.get("offer_link") or "", cv_path]
    row_number = sheets_client.append_row(sheets, cfg.google_sheet_id, cfg.google_sheet_tab, row)
    state_store.add_application(conn, company, role, "offre repérée", row_number, result.get("offer_link"), cv_path)
    print(f"  -> offre pertinente ajoutée : {company} / {role} (ligne {row_number}, CV: {cv_path})")


def handle_confirmation(cfg, conn, sheets, claude, email, result) -> None:
    match = matcher.match_application(
        conn, claude, cfg.claude_model_classification, result.get("company", ""), result.get("role", ""),
        email.subject, email.body, CONFIRMATION_STATUSES,
    )
    if match is None:
        print("  -> confirmation reçue mais aucune candidature correspondante trouvée, ignoré")
        return
    sheets_client.update_status(sheets, cfg.google_sheet_id, cfg.google_sheet_tab, match["sheet_row"], "postulé")
    state_store.update_application_status(conn, match["id"], "postulé")
    print(f"  -> statut mis à jour : {match['company']} / {match['role']} -> postulé")


def handle_response(cfg, conn, sheets, claude, email, result) -> None:
    if result.get("response_kind") not in ("entretien", "refus"):
        print("  -> réponse d'entreprise non classifiable (ni entretien ni refus), ignoré")
        return
    match = matcher.match_application(
        conn, claude, cfg.claude_model_classification, result.get("company", ""), result.get("role", ""),
        email.subject, email.body, RESPONSE_STATUSES,
    )
    if match is None:
        print("  -> réponse reçue mais aucune candidature correspondante trouvée, ignoré")
        return
    status = result["response_kind"]
    sheets_client.update_status(sheets, cfg.google_sheet_id, cfg.google_sheet_tab, match["sheet_row"], status)
    state_store.update_application_status(conn, match["id"], status)
    print(f"  -> statut mis à jour : {match['company']} / {match['role']} -> {status}")


def run_once() -> None:
    cfg = load_config()
    conn = state_store.init_db(cfg.state_db_path)
    claude = anthropic.Anthropic(api_key=cfg.anthropic_api_key)
    sheets = sheets_client.get_service(cfg)
    sheets_client.ensure_header(sheets, cfg.google_sheet_id, cfg.google_sheet_tab)

    emails = mail_client.fetch_recent_emails(cfg)
    print(f"{len(emails)} mail(s) trouvé(s) dans la fenêtre de recherche.")

    for email in emails:
        if state_store.is_email_processed(conn, email.message_id):
            continue

        print(f"Mail : \"{email.subject}\" de {email.sender}")
        try:
            result = classifier.classify_email(
                claude, cfg.claude_model_classification, email.subject, email.sender, email.body,
                cfg.keywords, cfg.allowed_region,
            )
            email_type = result.get("email_type", "non_pertinent")
            if email_type == "offre":
                handle_offer(cfg, conn, sheets, claude, email, result)
            elif email_type == "confirmation_candidature":
                handle_confirmation(cfg, conn, sheets, claude, email, result)
            elif email_type == "reponse_entreprise":
                handle_response(cfg, conn, sheets, claude, email, result)
            else:
                print("  -> non pertinent")
            # Le mail n'est marqué comme traité qu'en cas de succès complet : une erreur
            # (réseau, crédit API épuisé, etc.) le laisse en attente pour un prochain cycle.
            state_store.mark_email_processed(conn, email.message_id, email_type)
        except anthropic.APIStatusError as exc:
            if exc.status_code == 400 and "credit balance is too low" in str(exc):
                print(
                    "  -> ARRÊT : crédit API Anthropic épuisé. Ajoute des crédits sur "
                    "console.anthropic.com puis relance main.py — les mails restants seront "
                    "retentés automatiquement (aucun n'a été perdu)."
                )
                break
            print(f"  -> ERREUR lors du traitement : {exc} (sera retenté au prochain cycle)")
        except Exception as exc:
            print(f"  -> ERREUR lors du traitement : {exc} (sera retenté au prochain cycle)")

    conn.close()


if __name__ == "__main__":
    run_once()
