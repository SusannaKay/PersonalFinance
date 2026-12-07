"""Unified monthly AI overview generator."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from openai import OpenAI

FALLBACK_OVERVIEW = {
    "insight": {
        "summary_short": "Impossibile generare insight AI per questo mese.",
        "patterns": [],
        "micro_actions": [],
        "zero_spend_days_target_next_month": 0,
    },
    "recap": {
        "title": "Recap non disponibile",
        "summary": "Impossibile generare il recap questo mese.",
        "wins": [],
        "watchouts": [],
        "focus_next_month": [],
        "recap_markdown": "Impossibile generare il recap questo mese.",
    },
    "checklist": {
        "micro_actions_done": [],
        "focus_done": [],
    },
}


def _get_client() -> OpenAI:
    if os.environ.get("AI_ENABLED", "").strip().lower() not in {"1", "true", "yes", "on"}:
        raise RuntimeError("AI_ENABLED is disabled")
    api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENAI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_API_KEY")
    base_url = os.environ.get("OPENAI_ENDPOINT") or os.environ.get("OPENAI_BASE_URL")
    kwargs: Dict[str, Any] = {"api_key": api_key}
    if base_url:
        normalized = base_url.rstrip("/")
        if normalized.endswith("/chat/completions"):
            normalized = normalized[: -len("/chat/completions")]
        kwargs["base_url"] = normalized
    return OpenAI(**kwargs)


def _format_amount(value: Any) -> str:
    try:
        numeric = float(value or 0.0)
    except (TypeError, ValueError):
        numeric = 0.0
    return f"{numeric:.2f}"


def _serialize_top_categories(monthly_summary: Dict[str, Any]) -> str:
    categories = monthly_summary.get("by_category") or []
    if not categories:
        return "Nessuna categoria rilevante."
    formatted = []
    for item in categories[:3]:
        label = item.get("label") or item.get("category_id") or "Senza etichetta"
        formatted.append(f"{label}: {_format_amount(item.get('amount_sum'))} EUR")
    return "; ".join(formatted)


def _serialize_top_merchants(monthly_summary: Dict[str, Any]) -> str:
    merchants = monthly_summary.get("top_merchants") or []
    if not merchants:
        return "Nessun merchant rilevante."
    formatted = []
    for item in merchants[:3]:
        name = item.get("merchant_clean") or "Sconosciuto"
        formatted.append(f"{name}: {_format_amount(item.get('total_spent'))} EUR")
    return "; ".join(formatted)


def build_overview_prompt(recap_input: Dict[str, Any]) -> str:
    """Create the structured prompt for the monthly overview."""

    year = recap_input.get("year")
    month = recap_input.get("month")
    behavior = recap_input.get("behavior_features") or {}
    monthly_summary = recap_input.get("monthly_summary") or {}
    trend = recap_input.get("trend_3m") or {}

    total_expenses = _format_amount(monthly_summary.get("total_expenses"))
    total_income = _format_amount(monthly_summary.get("total_income"))
    net = _format_amount(monthly_summary.get("net"))

    buckets = behavior.get("buckets") or {}
    essentials = _format_amount(buckets.get("essentials_spent"))
    discretionary = _format_amount(buckets.get("discretionary_spent"))
    growth = _format_amount(buckets.get("growth_spent"))
    zero_spend_days = int(behavior.get("zero_spend_days") or 0)
    days_with_spend = int(behavior.get("days_with_any_spend") or 0)
    weekend_spent = _format_amount(behavior.get("weekend_spent"))
    weekday_spent = _format_amount(behavior.get("weekday_spent"))

    trend_agg = trend.get("aggregates") or {}
    deltas = trend_agg.get("delta_current_vs_avg") or {}
    delta_total = _format_amount(deltas.get("total_expenses"))
    delta_discretionary = _format_amount(deltas.get("discretionary_spent"))
    delta_essentials = _format_amount(deltas.get("essentials_spent"))
    delta_growth = _format_amount(deltas.get("growth_spent"))

    categories = _serialize_top_categories(monthly_summary)
    merchants = _serialize_top_merchants(monthly_summary)

    prompt_lines = [
        f"Periodo analizzato: anno {year}, mese {str(month).zfill(2)}.",
        (
          "KPI del mese: spesa totale "
          f"{total_expenses} EUR, entrate totali {total_income} EUR, netto {net} EUR."
        ),
        (
          "Distribuzione essenziali / discrezionali / crescita: "
          f"{essentials} / {discretionary} / {growth} EUR."
        ),
        (
          "Giorni con spesa vs zero-spend: "
          f"{days_with_spend} vs {zero_spend_days}. "
          f"Weekend vs feriali: {weekend_spent} EUR vs {weekday_spent} EUR."
        ),
        (
          "Trend ultimi 3 mesi (delta mese corrente vs media): "
          f"totale {delta_total} EUR, discrezionale {delta_discretionary} EUR, "
          f"essenziali {delta_essentials} EUR, crescita {delta_growth} EUR."
        ),
        f"Top 3 categorie: {categories}.",
        f"Top 3 merchant: {merchants}.",
    ]

    prompt_lines.append(
        "Sei un coach di comportamento finanziario personale. Non dai consigli di investimento o fiscali. "
        "Tono gentile, non giudicante, pratico."
    )
    prompt_lines.append(
        "Devi produrre due blocchi coordinati: \n"
        "1) blocco insight numerico e azionabile (Insight AI).\n"
        "2) blocco narrativo di recap con focus pratici (Recap AI del mese)."
    )
    prompt_lines.append(
        "Restituisci SOLO un oggetto JSON, senza testo fuori dal JSON, con questa struttura esatta:\n"
        "{\n"
        '  "insight": {\n'
        '    "summary_short": "Max 3 frasi sui numeri del mese.",\n'
        '    "patterns": [\n'
        '      "Pattern numerici/comportamentali, es: \'Spese discrezionali +23% rispetto alla media 3 mesi\'."\n'
        "    ],\n"
        '    "micro_actions": [\n'
        '      "3 azioni pratiche, 1 frase ciascuna, es: \'Imposta un tetto di 150€ per delivery e controlla a metà mese\'."\n'
        "    ],\n"
        '    "zero_spend_days_target_next_month": 5\n'
        "  },\n"
        '  "recap": {\n'
        '    "title": "Titolo breve del mese.",\n'
        '    "summary": "3–4 frasi che raccontano l\'andamento del mese con contesto.",\n'
        '    "wins": [\n'
        '      "2–4 cose che stanno funzionando.",\n'
        '      "..."\n'
        "    ],\n"
        '    "watchouts": [\n'
        '      "2–4 cose da tenere d\'occhio.",\n'
        '      "..."\n'
        "    ],\n"
        '    "focus_next_month": [\n'
        '      "3 focus realistici per il prossimo mese.",\n'
        '      "Questi 3 punti verranno proposti come \'obiettivi\' nella UI."\n'
        "    ],\n"
        '    "recap_markdown": "Testo markdown con 3–5 paragrafi + 3 bullet di focus."\n'
        "  }\n"
        "}"
    )
    prompt_lines.append(
        "Regole: evita giudizi morali, usa tono di incoraggiamento. Rispetta lo schema e i vincoli di lunghezza."
    )
    prompt_lines.append(
        "Includi SEMPRE un campo zero_spend_days_target_next_month nel JSON, che rappresenta il numero di giorni senza spesa suggerito per il mese successivo, coerente con le abitudini attuali dell'utente (né troppo facile, né impossibile)."
    )

    return "\n".join(prompt_lines)


def _ensure_list_of_strings(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if isinstance(item, str) and item.strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _normalize_overview(payload: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("overview payload must be a dict")
    insight_raw = payload.get("insight") or {}
    recap_raw = payload.get("recap") or {}

    def _safe_int(value: Any) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return 0

    insight = {
        "summary_short": str(insight_raw.get("summary_short") or "").strip(),
        "patterns": _ensure_list_of_strings(insight_raw.get("patterns")),
        "micro_actions": _ensure_list_of_strings(insight_raw.get("micro_actions")),
        "zero_spend_days_target_next_month": _safe_int(
            insight_raw.get("zero_spend_days_target_next_month")
        ),
    }
    recap = {
        "title": str(recap_raw.get("title") or "").strip(),
        "summary": str(recap_raw.get("summary") or "").strip(),
        "wins": _ensure_list_of_strings(recap_raw.get("wins")),
        "watchouts": _ensure_list_of_strings(recap_raw.get("watchouts")),
        "focus_next_month": _ensure_list_of_strings(recap_raw.get("focus_next_month")),
        "recap_markdown": str(recap_raw.get("recap_markdown") or "").strip(),
    }

    checklist = {
        "micro_actions_done": [False] * len(insight["micro_actions"]),
        "focus_done": [False] * len(recap["focus_next_month"]),
    }

    return {"insight": insight, "recap": recap, "checklist": checklist}


def _fallback_copy() -> Dict[str, Any]:
    return json.loads(json.dumps(FALLBACK_OVERVIEW))


def generate_monthly_overview(recap_input: Dict[str, Any]) -> Dict[str, Any]:
    """Call OpenAI to create the unified monthly overview."""

    try:
        prompt = build_overview_prompt(recap_input)
        client = _get_client()
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Sei un coach di comportamento finanziario personale. "
                        "Aiuti a interpretare le abitudini di spesa in modo gentile e pratico. "
                        "Non dai consigli di investimento o fiscali."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
        )
        content = completion.choices[0].message.content if completion.choices else None
        if not content:
            raise ValueError("Empty AI response")
        parsed = json.loads(content)
        return _normalize_overview(parsed)
    except Exception as exc:
        print(f"[monthly_overview] DEBUG: {exc}")
        return _fallback_copy()
