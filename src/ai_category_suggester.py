"""AI-powered fallback for merchant category suggestions."""
from __future__ import annotations

import json
import os
from typing import Tuple

try:
    from openai import OpenAI
except ImportError as exc:  # pragma: no cover - guard for optional dependency
    OpenAI = None  # type: ignore[assignment]
    _OPENAI_IMPORT_ERROR = exc
else:
    _OPENAI_IMPORT_ERROR = None

from db import CATEGORIES

SYSTEM_PROMPT = (
    "Sei un assistente che aiuta a classificare transazioni bancarie. "
    "Devi scegliere una sola category_id dalla lista fornita oppure 'unknown'. "
    "Sei estremamente sintetico e rispondi sempre con JSON valido."
)

DEFAULT_MODEL = (
    os.environ.get("OPENAI_CATEGORY_MODEL")
    or os.environ.get("OPENAI_MODEL")
    or "gpt-4o-mini"
)


def _get_client() -> OpenAI:
    """
    Return an OpenAI client using the OPENAI_KEY env var.
    """
    if OpenAI is None:
        raise RuntimeError(
            "Missing dependency 'openai'. Install it (pip install openai) to enable AI categorization."
        ) from _OPENAI_IMPORT_ERROR
    api_key = os.environ.get("OPENAI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_KEY environment variable")
    return OpenAI(api_key=api_key)


def build_category_prompt(
    merchant_clean: str, merchant_raw: str | None, amount: float | None
) -> str:
    """
    Build a compact system/user prompt instructing the model to choose
    ONE category_id from CATEGORIES or 'unknown'.
    The model must answer in JSON: {"category_id": "...", "reason": "..."}.
    """

    category_list = "\n".join(
        f"- {category_id}: {label}" for category_id, label in CATEGORIES.items()
    )

    details: list[str] = [f"merchant_clean: {merchant_clean or 'n/a'}"]
    if merchant_raw:
        details.append(f"merchant_raw: {merchant_raw}")
    if amount is not None:
        details.append(f"amount: {amount:.2f}")

    transaction_details = "\n".join(details)

    prompt = (
        "Assegna la transazione ad una categoria. Scegli solo dalla lista seguente, "
        "oppure rispondi 'unknown' se non hai abbastanza informazioni.\n"
        "Categorie disponibili:\n"
        f"{category_list}\n\n"
        "Rispondi SEMPRE e solo con JSON nel formato "
        '{"category_id": "...", "reason": "..."}.\n'
        "Esempio: "
        '{"category_id": "groceries", "reason": "È un supermercato / spesa alimentare."}\n\n'
        "Dati della transazione:\n"
        f"{transaction_details}"
    )
    return prompt


def suggest_category_ai(
    merchant_clean: str,
    merchant_raw: str | None = None,
    amount: float | None = None,
) -> Tuple[str, str]:
    """
    Call the LLM to suggest a category.

    Returns:
        (category_id, reason)
    where:
        - category_id is one of CATEGORIES keys or "unknown"
        - reason is a short natural language explanation
    """

    prompt = build_category_prompt(merchant_clean, merchant_raw, amount)

    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0,
            max_tokens=150,
        )
        message = completion.choices[0].message.content
        if not message:
            return "unknown", "AI error: empty response"
        payload = json.loads(message)
        category_id = payload.get("category_id", "unknown")
        if category_id not in CATEGORIES:
            category_id = "unknown"
        reason = payload.get("reason") or ""
        return category_id, reason.strip() or "Motivo non fornito"
    except json.JSONDecodeError as exc:
        return "unknown", f"AI error: invalid JSON ({exc})"
    except Exception as exc:  # broad catch to prevent crashes upstream
        return "unknown", f"AI error: {exc}"
