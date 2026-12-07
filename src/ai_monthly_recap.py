"""Monthly recap generation using OpenAI."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from openai import OpenAI

DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
ITALIAN_MONTHS = [
    "Gennaio",
    "Febbraio",
    "Marzo",
    "Aprile",
    "Maggio",
    "Giugno",
    "Luglio",
    "Agosto",
    "Settembre",
    "Ottobre",
    "Novembre",
    "Dicembre",
]


def _get_client() -> OpenAI:
    if os.environ.get("AI_ENABLED", "").strip().lower() not in {"1", "true", "yes", "on"}:
        raise RuntimeError("AI_ENABLED is disabled")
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


def _serialize_categories(categories: List[Dict[str, Any]], limit: int = 5) -> str:
    if not categories:
        return "Nessuna categoria disponibile."
    parts = []
    for item in categories[:limit]:
        label = item.get("label") or item.get("category_id") or "Senza categoria"
        parts.append(f"{label}: { _format_amount(item.get('amount_sum')) }")
    return "; ".join(parts)


def _serialize_merchants(merchants: List[Dict[str, Any]], limit: int = 5) -> str:
    if not merchants:
        return "Nessun merchant rilevante."
    formatted = []
    for merchant in merchants[:limit]:
        name = merchant.get("merchant_clean") or "Sconosciuto"
        total = _format_amount(merchant.get("total_spent"))
        count = merchant.get("transactions_count") or 0
        formatted.append(f"{name}: {total} EUR ({count} transazioni)")
    return "; ".join(formatted)


def build_recap_prompt(recap_input: Dict[str, Any]) -> str:
    """
    Build a compact Italian prompt describing the key insights for the recap.
    """

    year = recap_input.get("year")
    month = recap_input.get("month")
    summary = recap_input.get("monthly_summary", {})
    behavior = recap_input.get("behavior_features", {}) or {}
    trend = recap_input.get("trend_3m", {}) or {}

    total_expenses = _format_amount(summary.get("total_expenses"))
    total_income = _format_amount(summary.get("total_income"))
    net = _format_amount(summary.get("net"))

    buckets = behavior.get("buckets", {}) or {}
    essentials = _format_amount(buckets.get("essentials_spent"))
    discretionary = _format_amount(buckets.get("discretionary_spent"))
    growth = _format_amount(buckets.get("growth_spent"))
    zero_spend_days = behavior.get("zero_spend_days", 0)
    days_with_any_spend = behavior.get("days_with_any_spend", 0)

    trend_agg = trend.get("aggregates", {}) or {}
    deltas = trend_agg.get("delta_current_vs_avg", {}) or {}
    delta_total = _format_amount(deltas.get("total_expenses"))
    delta_discretionary = _format_amount(deltas.get("discretionary_spent"))

    categories = summary.get("by_category") or []
    top_merchants = summary.get("top_merchants") or []
    tags = summary.get("by_tag") or []
    top_tags = (
        "; ".join(
            f"{item.get('tag')}: {_format_amount(item.get('amount_sum'))}"
            for item in tags[:5]
        )
        if tags
        else "Nessun tag disponibile."
    )

    prompt_lines = [
        f"Mese analizzato: {year}-{str(month).zfill(2)}.",
        f"Entrate totali: {total_income} EUR; Spese totali: {total_expenses} EUR; Net: {net} EUR.",
        f"Bucket comportamentali -> Essenziali: {essentials}, Discrezionali: {discretionary}, Crescita: {growth}.",
        f"Giorni con spesa: {days_with_any_spend}; Giorni senza spesa: {zero_spend_days}.",
        f"Trend 3 mesi: delta spese totali vs media = {delta_total}, delta spese discrezionali = {delta_discretionary}.",
        f"Categorie principali: {_serialize_categories(categories)}.",
        f"Tag principali: {top_tags}",
        f"Top merchant: {_serialize_merchants(top_merchants)}.",
    ]

    prompt_lines.append(
        "Usa i dati per generare un recap empatico e pratico in italiano. "
        "Evidenzia cosa sta funzionando, cosa richiede attenzione e tre focus realistici per il mese successivo."
    )
    prompt_lines.append(
        "Rispondi SOLO con JSON valido, senza testo extra, con schema:"
        '{'
        '"title": "...", '
        '"summary": "...", '
        '"wins": ["...", "..."], '
        '"watchouts": ["...", "..."], '
        '"focus_next_month": ["...", "...", "..."], '
        '"recap_markdown": "..."'
        '}. '
        "Rispetta il tono di un coach incoraggiante, senza giudizi morali e senza offrire consulenza fiscale o d'investimento."
    )

    return "\n".join(prompt_lines)


def _fallback_payload() -> Dict[str, Any]:
    return {
        "title": "Recap non disponibile",
        "summary": "Impossibile generare il recap questo mese.",
        "wins": [],
        "watchouts": [],
        "focus_next_month": [],
        "recap_markdown": "Impossibile generare il recap questo mese.",
    }


def _apply_defaults(data: Dict[str, Any]) -> Dict[str, Any]:
    fallback = _fallback_payload()
    result = {}
    for key, default in fallback.items():
        value = data.get(key) if isinstance(data, dict) else None
        if key in {"wins", "watchouts", "focus_next_month"}:
            result[key] = value if isinstance(value, list) else list(default)
        else:
            result[key] = str(value) if value is not None else default
    return result


def _format_month_label(year: int, month: int) -> str:
    idx = month - 1
    label = ITALIAN_MONTHS[idx] if 0 <= idx < len(ITALIAN_MONTHS) else str(month)
    return f"{label} {year}"


def _build_local_recap(recap_input: Dict[str, Any]) -> Dict[str, Any]:
    summary = recap_input.get("monthly_summary") or {}
    behavior = recap_input.get("behavior_features") or {}
    trend = recap_input.get("trend_3m") or {}
    aggregates = trend.get("aggregates") or {}
    deltas = aggregates.get("delta_current_vs_avg") or {}
    buckets = behavior.get("buckets") or {}
    categories = summary.get("by_category") or []

    year_value = recap_input.get("year") or summary.get("year") or 0
    month_value = recap_input.get("month") or summary.get("month") or 1
    try:
        year_int = int(year_value)
    except (TypeError, ValueError):
        year_int = 0
    try:
        month_int = int(month_value)
    except (TypeError, ValueError):
        month_int = 1
    month_label = _format_month_label(year_int, month_int)

    total_expenses = float(summary.get("total_expenses") or 0.0)
    total_income = float(summary.get("total_income") or 0.0)
    net = float(summary.get("net") or (total_income + total_expenses))
    zero_spend_days = int(behavior.get("zero_spend_days") or 0)
    days_with_spend = int(behavior.get("days_with_any_spend") or 0)
    avg_total_expenses = float(aggregates.get("avg_total_expenses") or 0.0)
    delta_total = float(deltas.get("total_expenses") or 0.0)

    summary_text = (
        f"In {month_label} hai registrato spese per {_format_amount(abs(total_expenses))} EUR "
        f"a fronte di entrate pari a {_format_amount(total_income)} EUR. "
        f"Il saldo del mese è {_format_amount(net)} EUR."
    )
    if delta_total > 0:
        summary_text += (
            f" Hai speso {_format_amount(delta_total)} EUR in più rispetto alla media degli ultimi mesi."
        )
    elif delta_total < 0:
        summary_text += (
            f" Le uscite risultano inferiori alla media trimestrale di {_format_amount(abs(delta_total))} EUR."
        )

    wins: List[str] = []
    if avg_total_expenses and abs(total_expenses) < abs(avg_total_expenses):
        wins.append(
            "Le spese complessive sono inferiori alla media degli ultimi tre mesi: segno che il controllo sta funzionando."
        )
    if zero_spend_days >= 10:
        wins.append(f"Hai ottenuto {zero_spend_days} giorni senza spese, ottimo per ricaricare le energie mentali.")
    if total_income > abs(total_expenses):
        wins.append("Le entrate hanno compensato le uscite principali, lasciando margine per i prossimi obiettivi.")
    if not wins:
        wins.append("Stai mantenendo costanza nel monitoraggio delle categorie più rilevanti.")

    watchouts: List[str] = []
    if net < 0:
        watchouts.append(
            f"Il saldo è negativo di {_format_amount(abs(net))} EUR: serve riallineare entrate e uscite."
        )
    if delta_total > 0:
        watchouts.append(
            "Le spese correnti superano la media recente: individua due categorie da contenere già dal prossimo mese."
        )
    essentials = abs(float(buckets.get("essentials_spent") or 0.0))
    discretionary = abs(float(buckets.get("discretionary_spent") or 0.0))
    if discretionary > essentials * 0.9 and discretionary > 0:
        watchouts.append(
            "Il peso delle spese discrezionali è paragonabile a quello delle spese essenziali: valuta se tutte sono davvero prioritarie."
        )
    if not watchouts:
        watchouts.append("Monitora le spese variabili per evitare che erodano il margine creato nel mese.")

    focus: List[str] = []
    if categories:
        top_category = categories[0]
        label = top_category.get("label") or top_category.get("category_id") or "la categoria principale"
        focus.append(f"Definisci un tetto massimo per {label} e verifica a metà mese se sei allineato al piano.")
    if zero_spend_days < 12:
        focus.append("Inserisci in agenda due giornate no-spend ogni settimana per tenere il ritmo.")
    else:
        focus.append("Mantieni il rituale delle giornate no-spend per consolidare la disciplina.")
    focus.append(
        "Organizza un check-in finanziario rapido (15 minuti) ogni lunedì per confrontare budget e trend."
    )
    while len(focus) < 3:
        focus.append("Automatizza un piccolo accantonamento a inizio mese per alleggerire le spese impreviste.")

    focus = focus[:3]

    markdown_lines = [
        f"### {month_label}",
        "",
        summary_text,
        "",
        "#### Cose che stanno funzionando",
        *[f"- {item}" for item in wins],
        "",
        "#### Cose da monitorare",
        *[f"- {item}" for item in watchouts],
        "",
        "#### Focus per il prossimo mese",
        *[f"1. {focus[0]}", f"2. {focus[1]}", f"3. {focus[2]}"],
    ]

    return {
        "title": f"Recap sintetico · {month_label}",
        "summary": summary_text,
        "wins": wins,
        "watchouts": watchouts,
        "focus_next_month": focus,
        "recap_markdown": "\n".join(markdown_lines),
    }


def generate_monthly_recap(recap_input: Dict[str, Any]) -> Dict[str, Any]:
    """
    Call OpenAI to create a structured monthly recap in Italian.
    """

    prompt = build_recap_prompt(recap_input)
    client = _get_client()

    try:
        response = client.chat.completions.create(
            model=os.environ.get("OPENAI_MODEL", DEFAULT_MODEL),
            temperature=0.4,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Sei un coach finanziario che offre osservazioni incoraggianti "
                        "sulle abitudini di spesa. Non dare consigli di investimento o fiscali."
                    ),
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
        )
        content = (
            response.choices[0].message.content
            if response and response.choices
            else ""
        )
        if not content:
            raise ValueError("Empty AI response")
        parsed = json.loads(content)
        return _apply_defaults(parsed)
    except Exception as ai_error:
        print(f"[monthly_recap] AI error: {ai_error}")
        try:
            return _build_local_recap(recap_input)
        except Exception as build_error:
            print(f"[monthly_recap] Local recap error: {build_error}")
            return _fallback_payload()
