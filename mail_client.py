"""Lecture des mails iCloud via IMAP."""
from __future__ import annotations

import email
import imaplib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.header import decode_header
from email.utils import parsedate_to_datetime

from config import Config


@dataclass
class EmailMessage:
    message_id: str
    subject: str
    sender: str
    date: datetime | None
    body: str


def _decode(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = ""
    for text, encoding in parts:
        if isinstance(text, bytes):
            decoded += text.decode(encoding or "utf-8", errors="replace")
        else:
            decoded += text
    return decoded


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?(</\1>)", " ", html)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def _extract_body(msg: email.message.Message) -> str:
    if msg.is_multipart():
        plain, html = "", ""
        for part in msg.walk():
            disposition = str(part.get("Content-Disposition") or "")
            if "attachment" in disposition:
                continue
            content_type = part.get_content_type()
            try:
                payload = part.get_payload(decode=True)
            except Exception:
                payload = None
            if not payload:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            if content_type == "text/plain" and not plain:
                plain = text
            elif content_type == "text/html" and not html:
                html = text
        if plain.strip():
            return plain.strip()
        if html.strip():
            return _html_to_text(html)
        return ""
    payload = msg.get_payload(decode=True)
    if not payload:
        return ""
    charset = msg.get_content_charset() or "utf-8"
    text = payload.decode(charset, errors="replace")
    if msg.get_content_type() == "text/html":
        return _html_to_text(text)
    return text.strip()


def fetch_recent_emails(config: Config) -> list[EmailMessage]:
    imap = imaplib.IMAP4_SSL(config.imap_host)
    try:
        imap.login(config.icloud_email, config.icloud_app_password)
        imap.select(config.imap_folder)

        since_date = (datetime.now() - timedelta(days=config.lookback_days)).strftime("%d-%b-%Y")
        status, data = imap.search(None, f'(SINCE "{since_date}")')
        if status != "OK":
            raise RuntimeError(f"Échec de la recherche IMAP : {status}")

        messages: list[EmailMessage] = []
        for num in data[0].split():
            # iCloud n'honore pas la macro RFC822 (retourne un résultat vide) ; BODY.PEEK[]
            # fonctionne et a l'avantage de ne pas marquer le mail comme lu.
            status, raw = imap.fetch(num, "(BODY.PEEK[])")
            if status != "OK" or not raw or not raw[0]:
                continue
            msg = email.message_from_bytes(raw[0][1])
            message_id = msg.get("Message-ID", "").strip() or f"no-id-{num.decode()}"
            date_header = msg.get("Date")
            try:
                date = parsedate_to_datetime(date_header) if date_header else None
            except (TypeError, ValueError):
                date = None
            messages.append(
                EmailMessage(
                    message_id=message_id,
                    subject=_decode(msg.get("Subject")),
                    sender=_decode(msg.get("From")),
                    date=date,
                    body=_extract_body(msg),
                )
            )
        return messages
    finally:
        try:
            imap.logout()
        except Exception:
            pass
