"""Generate behavioral insights via OpenAI."""

from __future__ import annotations

import json
import os
from typing import Any, Dict

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None  # type: ignore[assignment]

FALLBACK_RESPONSE: Dict[str, Any] = {
    "summary": "Impossibile generare l'analisi in questo momento.",
    "patterns": [],
    "suggestions": [],
}


def _get_client() -> OpenAI:
    if OpenAI is None:
        raise RuntimeError(
            "Missing dependency 'openai'. Install it (pip install openai) to enable behavior insights."
        )
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("BANK_CLEANER_AI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY/BANK_CLEANER_AI_KEY environment variable")
    return OpenAI(api_key=api_key)


def build_behavior_prompt(features: Dict[str, Any]) -> str:
    """Build the natural-language instructions sent to the LLM."""

    features_json = json.dumps(features, ensure_ascii=False)
    prompt = (
        "Agisci come un coach finanziario. Ti fornisco un JSON con metriche "
        "comportamentali del mese corrente:\n"
        f"{features_json}\n\n"
        "Descrivi cosa contiene il JSON e segui queste istruzioni:\n"
        "- riassumi il mese in 2-3 frasi chiare e concise;\n"
        "- evidenzia 2-3 pattern comportamentali rilevanti (es. più spesa discrezionale, crescita, essenziali ok);\n"
        "- proponi 3 micro-azioni realistiche per il mese prossimo.\n"
        "Rispondi SOLO con JSON valido nel formato esatto:\n"
        "{\n"
        '  "summary": "...",\n'
        '  "patterns": ["...", "...", "..."],\n'
        '  "suggestions": ["...", "...", "..."]\n'
        "}."
    )
    return prompt


def generate_behavior_insights(features: Dict[str, Any]) -> Dict[str, Any]:
    """Call OpenAI to summarize behavior metrics."""

    prompt = build_behavior_prompt(features)
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Sei un coach finanziario che interpreta metriche comportamentali "
                        "e offre consigli pratici in italiano. Mantieni un tono incoraggiante."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=400,
        )
        message = completion.choices[0].message.content if completion.choices else None
        if not message:
            raise ValueError("empty response")
        payload = json.loads(message)
        for key in ("summary", "patterns", "suggestions"):
            if key not in payload:
                raise ValueError(f"Missing key: {key}")

        summary = payload["summary"]
        patterns = payload.get("patterns")
        suggestions = payload.get("suggestions")

        if not isinstance(summary, str):
            raise ValueError("summary must be a string")
        if not isinstance(patterns, list) or not all(isinstance(item, str) for item in patterns):
            raise ValueError("patterns must be a list of strings")
        if not isinstance(suggestions, list) or not all(isinstance(item, str) for item in suggestions):
            raise ValueError("suggestions must be a list of strings")

        return {
            "summary": summary.strip(),
            "patterns": [item.strip() for item in patterns],
            "suggestions": [item.strip() for item in suggestions],
        }
    except Exception:
        return FALLBACK_RESPONSE.copy()
