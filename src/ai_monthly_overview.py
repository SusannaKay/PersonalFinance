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
    },
    "recap": {
        "title": "Recap non disponibile",
        "summary": "Impossibile generare il recap questo mese.",
        "wins": [],
        "watchouts": [],
        "focus_next_month": [],
        "recap_markdown": "Impossibile generare il recap questo mese.",
    },
}


def _get_client() -> OpenAI:
    api_key = os.environ.get("OPENAI_KEY")
    if not api_key:
        raise RuntimeError("Missing OPENAI_KEY")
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
        f"Entrate totali: {total_income} EUR. Spese totali: {total_expenses} EUR. Netto: {net} EUR.",
        f"Bucket comportamentali (spesa): Essenziali {essentials} EUR, Discrezionali {discretionary} EUR, Crescita {growth} EUR.",
        f"Giorni con spesa: {days_with_spend}. Giorni zero-spend: {zero_spend_days}.",
        f"Spesa weekend vs feriali: {weekend_spent} EUR vs {weekday_spent} EUR.",
        (
            "Trend 3 mesi (delta vs media): "
            f"totale {delta_total} EUR, discrezionale {delta_discretionary} EUR, "
            f"essenziali {delta_essentials} EUR, crescita {delta_growth} EUR."
        ),
        f"Top categorie del mese: {categories}.",
        f"Top 3 merchant del mese: {merchants}.",
    ]

    prompt_lines.append(
        "Agisci come un coach di comportamento finanziario: sei gentile, pratico, non giudicante. "
        "Non dai consigli di investimento o fiscali."
    )
    prompt_lines.append(
        "Devi produrre DUE blocchi coordinati: "
        "1) un blocco di insight numerici e azionabili per la sezione 'Insight AI'; "
        "2) un blocco narrativo e motivazionale per la sezione 'Recap AI del mese', "
        "includendo anche tre focus pratici per il prossimo mese."
    )
    prompt_lines.append(
        "Rispondi in italiano, sii chiaro e concreto. Restituisci SOLO un oggetto JSON (nessun testo extra) "
        "con questo schema esatto:\n"
        "{\n"
        '  "insight": {\n'
        '    "summary_short": "Max 3 frasi sui numeri del mese",\n'
        '    "patterns": ["pattern 1", "pattern 2", ...],\n'
        '    "micro_actions": ["azione 1", "azione 2", "azione 3"]\n'
        "  },\n"
        '  "recap": {\n'
        '    "title": "Titolo breve",\n'
        '    "summary": "3-4 frasi narrative",\n'
        '    "wins": ["cosa funziona", "..."],\n'
        '    "watchouts": ["attenzione su...", "..."],\n'
        '    "focus_next_month": ["focus 1", "focus 2", "focus 3"],\n'
        '    "recap_markdown": "testo markdown con 3-5 paragrafi + 3 bullet di focus"\n'
        "  }\n"
        "}"
    )
    prompt_lines.append(
        "Regole per il blocco 'insight': summary_short massimo tre frasi sui numeri, "
        "ogni voce di 'patterns' deve descrivere un pattern quantificabile (con % o confronto), "
        "le 'micro_actions' sono tre comandi concreti e brevi in forma imperativa."
    )
    prompt_lines.append(
        "Regole per il blocco 'recap': titolo breve, summary narrativo gentile, "
        "wins e watchouts tra 2 e 4 elementi ciascuno, "
        "focus_next_month contiene tre idee realistici che verranno usate come suggerimenti di regole. "
        "Il recap_markdown deve includere 3-5 paragrafi e chiudere con 3 bullet di focus."
    )
    prompt_lines.append(
        "Usa un tono incoraggiante, evita giudizi morali. Nessuna introduzione o spiegazione esterna al JSON."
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

    insight = {
        "summary_short": str(insight_raw.get("summary_short") or "").strip(),
        "patterns": _ensure_list_of_strings(insight_raw.get("patterns")),
        "micro_actions": _ensure_list_of_strings(insight_raw.get("micro_actions")),
    }
    recap = {
        "title": str(recap_raw.get("title") or "").strip(),
        "summary": str(recap_raw.get("summary") or "").strip(),
        "wins": _ensure_list_of_strings(recap_raw.get("wins")),
        "watchouts": _ensure_list_of_strings(recap_raw.get("watchouts")),
        "focus_next_month": _ensure_list_of_strings(recap_raw.get("focus_next_month")),
        "recap_markdown": str(recap_raw.get("recap_markdown") or "").strip(),
    }

    return {"insight": insight, "recap": recap}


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
