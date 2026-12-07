"""AI helper that suggests optional tags for transactions."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List

try:  # pragma: no cover - optional dependency
    from openai import OpenAI
except ImportError as exc:  # pragma: no cover
    OpenAI = None  # type: ignore[assignment]
    _OPENAI_IMPORT_ERROR = exc
else:  # pragma: no cover
    _OPENAI_IMPORT_ERROR = None

TAG_VOCAB = [
    "growth",
    "self-care",
    "comfort",
    "recurring",
    "travel",
    "pet",
    "gift",
]

TAG_DESCRIPTIONS = {
    "growth": "Spese che fanno crescere: corsi, libri, strumenti, formazione.",
    "self-care": "Cura personale vissuta come benessere: terapeuta, visite, farmaci, parrucchiere.",
    "comfort": "Piccoli piaceri/coccole: snack, dolci, food delivery non necessario, treat.",
    "recurring": "Spese ricorrenti: abbonamenti, canoni mensili/annuali (Netflix, iCloud, palestra).",
    "travel": "Spese viaggio: treno, aereo, hotel, Airbnb, carburante per viaggi.",
    "pet": "Spese per animali domestici.",
    "gift": "Regali o acquisti per altre persone.",
}

DEFAULT_MODEL = (
    os.environ.get("OPENAI_TAG_MODEL") or os.environ.get("OPENAI_MODEL") or "gpt-4o-mini"
)


def _invalid_response() -> Dict[str, Any]:
    return {"tags": [], "reason": "Errore IA o risposta non valida"}


def _get_client() -> OpenAI:
    if os.environ.get("AI_ENABLED", "").strip().lower() not in {"1", "true", "yes", "on"}:
        raise RuntimeError("AI_ENABLED is disabled")
    api_key = os.environ.get("OPENAI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_KEY")
    if OpenAI is None:
        raise RuntimeError(
            "Missing dependency 'openai'. Install it (pip install openai) to enable AI tag suggestions."
        ) from _OPENAI_IMPORT_ERROR
    return OpenAI(api_key=api_key)


def build_tag_prompt(transaction: Dict[str, Any]) -> str:
    """
    Build an Italian prompt instructing the model to suggest tags from TAG_VOCAB.
    """

    tag_explanations = "\n".join(
        f"- {tag}: {description}" for tag, description in TAG_DESCRIPTIONS.items()
    )

    details: List[str] = []
    for field in ("date", "merchant_clean", "merchant_raw", "amount", "category_id"):
        value = transaction.get(field)
        if value in (None, ""):
            continue
        if field == "amount" and isinstance(value, (int, float)):
            details.append(f"{field}: {float(value):.2f}")
        else:
            details.append(f"{field}: {value}")

    transaction_details = "\n".join(details) or "Nessun dettaglio aggiuntivo"

    prompt = (
        "Sei un assistente che suggerisce tag per transazioni bancarie.\n"
        "Tag disponibili e loro significato:\n"
        f"{tag_explanations}\n\n"
        "Istruzioni:\n"
        "- Scegli al massimo 3 tag SOLO dalla lista sopra.\n"
        "- Sii conservativo: se non sei sicuro, restituisci lista vuota.\n"
        "- Rispondi SOLO con JSON valido nel formato esatto:\n"
        '{"tags": ["tag1","tag2"], "reason": "spiegazione breve in italiano"}.\n'
        "- La spiegazione deve essere breve e in italiano.\n\n"
        "Dettagli transazione:\n"
        f"{transaction_details}"
    )

    return prompt


def suggest_tags_for_transaction(transaction: Dict[str, Any]) -> Dict[str, Any]:
    """
    Call the OpenAI chat completion API to suggest tags for a transaction.
    """

    prompt = build_tag_prompt(transaction)
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": "Rispondi sempre e solo con JSON oggettivo e conciso.",
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0,
            max_tokens=200,
        )
        message = completion.choices[0].message.content
        if not message:
            raise ValueError("empty response")
        payload = json.loads(message)
    except (json.JSONDecodeError, ValueError):
        return _invalid_response()
    except Exception:
        return _invalid_response()

    if not isinstance(payload, dict):
        return _invalid_response()

    raw_tags = payload.get("tags", [])
    filtered: List[str] = []
    if isinstance(raw_tags, list):
        for tag in raw_tags:
            if not isinstance(tag, str):
                continue
            normalized = tag.strip().lower()
            if normalized in TAG_VOCAB and normalized not in filtered:
                filtered.append(normalized)
            if len(filtered) == 3:
                break

    reason = payload.get("reason")
    reason_str = str(reason).strip() if reason else ""
    if not reason_str:
        reason_str = "Motivazione non fornita"

    return {"tags": filtered, "reason": reason_str}
