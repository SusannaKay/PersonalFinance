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
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")


def _get_client() -> OpenAI:
    if os.environ.get("AI_ENABLED", "").strip().lower() not in {"1", "true", "yes", "on"}:
        raise RuntimeError("AI_ENABLED is disabled")
    if OpenAI is None:
        raise RuntimeError(
            "Missing dependency 'openai'. Install it (pip install openai) to enable behavior insights."
        )
    api_key = os.environ.get("OPENAI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_KEY environment variable")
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


def build_behavior_prompt_with_trend(features: Dict[str, Any], trend: Dict[str, Any]) -> str:
    """Prompt describing both current features and historical trend information."""

    features_json = json.dumps(features, ensure_ascii=False)
    trend_json = json.dumps(trend, ensure_ascii=False)
    prompt = (
        "Ecco due JSON:\n"
        f"- 'features' contiene le metriche del mese corrente:\n{features_json}\n"
        f"- 'trend' contiene la media mobile su 3 mesi e i delta:\n{trend_json}\n\n"
        "Analizza i dati e restituisci solo JSON valido nel formato esatto:\n"
        "{\n"
        '  "summary": "...",\n'
        '  "patterns": ["...", "...", "..."],\n'
        '  "suggestions": ["...", "...", "..."]\n'
        "}\n"
        "Regole:\n"
        "- riassumi il mese attuale in 2-3 frasi chiare;\n"
        "- spiega se il mese è un'anomalia, una continuità o un miglioramento rispetto al trend;\n"
        "- descrivi 2-3 pattern chiave osservati negli ultimi 3 mesi;\n"
        "- proponi 3 micro-azioni realistiche per il prossimo mese;\n"
        "- scrivi tutto in italiano semplice e concreto."
    )
    return prompt


def _parse_insights_payload(message: str) -> Dict[str, Any]:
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


def generate_behavior_insights(features: Dict[str, Any]) -> Dict[str, Any]:
    """Call OpenAI to summarize behavior metrics."""

    prompt = build_behavior_prompt(features)
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=DEFAULT_MODEL,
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
        return _parse_insights_payload(message)
    except Exception:
        return FALLBACK_RESPONSE.copy()


def generate_behavior_insights_with_trend(
    features: Dict[str, Any],
    trend: Dict[str, Any],
) -> Dict[str, Any]:
    """Call OpenAI to summarize current metrics plus a 3-month trend window."""

    prompt = build_behavior_prompt_with_trend(features, trend)
    try:
        client = _get_client()
        completion = client.chat.completions.create(
            model=DEFAULT_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Sei un coach finanziario che interpreta metriche mensili e trend trimestrali "
                        "per offrire consigli pratici e incoraggianti in italiano."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.3,
            max_tokens=500,
        )
        message = completion.choices[0].message.content if completion.choices else None
        if not message:
            raise ValueError("empty response")
        return _parse_insights_payload(message)
    except Exception:
        return FALLBACK_RESPONSE.copy()
