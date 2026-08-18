"""Génère une version du CV adaptée à une offre, en éditant le modèle .docx."""
from __future__ import annotations

import os
import re

import anthropic
import docx
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph

import state_store

GENERATE_TOOL = {
    "name": "generate_cv_content",
    "description": (
        "Génère le contenu à insérer dans un CV pour l'adapter à une offre précise : "
        "un résumé de profil reformulé et une courte liste de points forts pertinents."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": (
                    "Résumé de profil (2-3 phrases, à la 1ère personne ou nominal selon le style "
                    "d'origine), reformulé pour mettre en avant l'adéquation avec cette offre précise. "
                    "Reste factuel : ne pas inventer d'expérience non présente dans le CV de base."
                ),
            },
            "highlights": {
                "type": "array",
                "items": {"type": "string"},
                "description": "3 à 4 points forts courts (compétences/expériences) les plus pertinents pour cette offre.",
            },
        },
        "required": ["summary", "highlights"],
    },
}


def generate_cv_content(
    client: anthropic.Anthropic,
    model: str,
    company: str,
    role: str,
    job_description: str,
    base_summary: str,
) -> dict:
    prompt = f"""Voici le résumé de profil actuel du CV de base d'Emery Patrick Fokwang :
"{base_summary}"

Offre visée :
Entreprise : {company}
Poste : {role}
Description :
{job_description[:4000]}

Adapte ce résumé et propose des points forts pour cette offre précise, en appelant
generate_cv_content. Reste strictement factuel par rapport au profil d'origine."""

    response = client.messages.create(
        model=model,
        max_tokens=1024,
        tools=[GENERATE_TOOL],
        tool_choice={"type": "tool", "name": "generate_cv_content"},
        messages=[{"role": "user", "content": prompt}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "generate_cv_content":
            return block.input

    raise RuntimeError("Claude n'a pas renvoyé de contenu de CV structuré.")


def _find_heading_index(doc: docx.Document, heading_text: str) -> int | None:
    target = state_store.normalize(heading_text)
    for i, para in enumerate(doc.paragraphs):
        if state_store.normalize(para.text) == target:
            return i
    return None


def _replace_paragraph_text(paragraph, new_text: str) -> None:
    if paragraph.runs:
        base_font = paragraph.runs[0].font
        for run in paragraph.runs[1:]:
            run.text = ""
        paragraph.runs[0].text = new_text
        paragraph.runs[0].font.size = base_font.size
        paragraph.runs[0].font.name = base_font.name
        paragraph.runs[0].font.bold = base_font.bold
    else:
        paragraph.add_run(new_text)


def _insert_paragraph_after(paragraph, text: str, style=None):
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_paragraph = Paragraph(new_p, paragraph._parent)
    if style is not None:
        new_paragraph.style = style
    new_paragraph.add_run(text)
    return new_paragraph


def get_base_summary(config) -> str:
    doc = docx.Document(config.cv_template_path)
    idx = _find_heading_index(doc, config.cv_section_profil)
    if idx is None or idx + 1 >= len(doc.paragraphs):
        return ""
    return doc.paragraphs[idx + 1].text


def adapt_cv(config, company: str, role: str, generated_content: dict) -> str:
    doc = docx.Document(config.cv_template_path)

    profil_idx = _find_heading_index(doc, config.cv_section_profil)
    if profil_idx is not None and profil_idx + 1 < len(doc.paragraphs):
        _replace_paragraph_text(doc.paragraphs[profil_idx + 1], generated_content["summary"])

    competences_idx = _find_heading_index(doc, config.cv_section_competences)
    if competences_idx is not None:
        anchor = doc.paragraphs[competences_idx]
        bullet_style = None
        if competences_idx + 1 < len(doc.paragraphs):
            candidate_style = doc.paragraphs[competences_idx + 1].style
            if candidate_style and "List" in candidate_style.name:
                bullet_style = candidate_style
        # Insertion en ordre inversé juste après le titre, chaque insertion se plaçant
        # immédiatement après `anchor` (fixe) : le résultat final respecte l'ordre d'origine.
        for highlight in reversed(generated_content.get("highlights", [])):
            _insert_paragraph_after(anchor, highlight, style=bullet_style)

    os.makedirs(config.output_dir, exist_ok=True)
    safe_company = re.sub(r"[^\w\-]+", "_", company).strip("_") or "entreprise"
    safe_role = re.sub(r"[^\w\-]+", "_", role).strip("_") or "poste"
    output_path = os.path.join(config.output_dir, f"CV_{safe_company}_{safe_role}.docx")
    doc.save(output_path)
    return output_path
