"""Analisi locali delle spese: tutto si calcola qui, senza chiamate di rete.

Ogni funzione parte dai movimenti salvati nel database e restituisce numeri che
si possono rifare a mano. Le regole comuni:

- le spese sono gli importi negativi, esclusi i giroconti fra conti propri e i
  soldi messi in "Investimenti & Risparmio", che non sono consumi;
- giroconti e rimborsi in entrata non contano come entrate;
- il confronto usa fino a 3 mesi precedenti con dati. Se il mese scelto è ancora
  aperto, dei mesi precedenti si guardano solo gli stessi giorni.
"""
from __future__ import annotations

from calendar import monthrange
from dataclasses import dataclass
from datetime import date, datetime
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Tuple

from db import (
    REFUND_KEYWORDS,
    TRANSFER_KEYWORDS,
    get_account_holder,
    get_category_label,
    own_transfer_keywords,
)

BASELINE_MONTHS = 3
BASELINE_LOOKBACK = 6
HISTORY_MONTHS = 6
SMALL_PURCHASE_LIMIT = 10.0
SMALL_PURCHASE_MIN_COUNT = 3
SAVINGS_CATEGORIES = {"investments"}
# Parole troppo generiche per escludere un'uscita: un bonifico per l'affitto
# contiene "trasferimento" ma resta una spesa.
OUTGOING_TRANSFER_KEYWORDS = TRANSFER_KEYWORDS - {"transfer", "trasferimento"}
# Bollette e affitto variano o sono grandi: tolleranza più ampia sull'importo.
FLEXIBLE_AMOUNT_CATEGORIES = {"housing", "health", "subscriptions"}

YearMonth = Tuple[int, int]


@dataclass(frozen=True)
class Movement:
    id: int
    day: date
    merchant: str
    raw: str
    amount: float
    category_id: str
    kind: str  # spend | income | refund | transfer | saved

    @property
    def ym(self) -> YearMonth:
        return self.day.year, self.day.month

    @property
    def value(self) -> float:
        return abs(self.amount)


def _shift(ym: YearMonth, delta: int) -> YearMonth:
    index = ym[0] * 12 + (ym[1] - 1) + delta
    return index // 12, index % 12 + 1


def _month_end(ym: YearMonth) -> date:
    return date(ym[0], ym[1], monthrange(*ym)[1])


def _month_key(ym: YearMonth) -> str:
    return f"{ym[0]:04d}-{ym[1]:02d}"


def _round(value: float) -> float:
    return round(float(value) + 0.0, 2)


def _parse_day(value: object) -> Optional[date]:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _classify(
    amount: float, transaction_type: str, category_id: str, text: str, is_rule: bool, outgoing_keywords: Iterable[str]
) -> Optional[str]:
    if amount > 0:
        if transaction_type in {"income", "refund", "transfer"}:
            return transaction_type
        return "refund" if any(word in text for word in REFUND_KEYWORDS) else "income"
    if amount == 0:
        return None
    if transaction_type == "transfer":
        return "transfer"
    # Una ricorrenza confermata dall'utente è sempre una spesa.
    if not is_rule and any(word in text for word in outgoing_keywords):
        return "transfer"
    if category_id in SAVINGS_CATEGORIES:
        return "saved"
    return "spend"


def load_movements(conn, rules: Dict[str, Dict[str, Any]]) -> List[Movement]:
    outgoing_keywords = OUTGOING_TRANSFER_KEYWORDS | own_transfer_keywords(get_account_holder(conn))
    rows = conn.execute(
        """
        SELECT id, date, merchant_clean, merchant_raw, amount, category_id, transaction_type
        FROM transactions
        ORDER BY date, id
        """
    ).fetchall()
    movements: List[Movement] = []
    for row in rows:
        day = _parse_day(row["date"])
        if day is None:
            continue
        merchant = str(row["merchant_clean"] or row["merchant_raw"] or "Movimento")
        raw = str(row["merchant_raw"] or "")
        rule = rules.get(merchant)
        category_id = str(row["category_id"] or "unknown")
        kind = _classify(
            float(row["amount"] or 0.0),
            str(row["transaction_type"] or ""),
            category_id,
            f"{merchant} {raw}".lower(),
            bool(rule and rule["status"] == "confirmed"),
            outgoing_keywords,
        )
        if kind is not None:
            movements.append(Movement(int(row["id"]), day, merchant, raw, float(row["amount"]), category_id, kind))
    return movements


def load_rules(conn) -> Dict[str, Dict[str, Any]]:
    return {
        row["merchant_clean"]: dict(row)
        for row in conn.execute(
            "SELECT merchant_clean, status, expected_amount, expected_day, category_id, interval_months FROM recurring_rules"
        ).fetchall()
    }


def _coverage(movements: List[Movement], ym: YearMonth, today: date) -> Dict[str, Any]:
    """Fino a che giorno arrivano i dati del mese e se il mese si può dire chiuso."""
    first, last = movements[0].day, movements[-1].day
    end = _month_end(ym)
    start = end.replace(day=1)
    if last < start or first > end:
        covered = 0
    elif last > end:
        covered = end.day
    else:
        covered = last.day
    complete = covered > 0 and (last > end or (today > end and last.day >= end.day - 2))
    if complete:
        covered = end.day
    return {"covered_day": covered, "days_in_month": end.day, "complete": complete, "last_date": last.isoformat()}


def _baseline_months(movements: List[Movement], ym: YearMonth) -> List[YearMonth]:
    """Fino a 3 mesi precedenti con dati; il primo mese in archivio conta solo se è intero."""
    present = {movement.ym for movement in movements}
    first = movements[0].day
    months: List[YearMonth] = []
    for back in range(1, BASELINE_LOOKBACK + 1):
        candidate = _shift(ym, -back)
        if candidate not in present:
            continue
        if candidate == (first.year, first.month) and first.day > 3:
            continue
        months.append(candidate)
        if len(months) == BASELINE_MONTHS:
            break
    return months


def _interval_from_gap(gap: float) -> Optional[int]:
    for interval, low, high in ((1, 26, 35), (2, 55, 66), (3, 84, 98), (4, 114, 128), (6, 174, 192), (12, 350, 380)):
        if low <= gap <= high:
            return interval
    return None


def _detect_interval(charges: List[Movement]) -> Optional[int]:
    if len(charges) < 2:
        return None
    gaps = [(b.day - a.day).days for a, b in zip(charges, charges[1:])]
    interval = _interval_from_gap(median(gaps))
    if interval is None or (interval < 6 and len(charges) < 3):
        return None
    tolerance = 7 if interval == 1 else 14
    regular = sum(1 for gap in gaps if abs(gap - interval * 30.44) <= tolerance)
    if regular / len(gaps) < 0.75:
        return None
    typical = median(charge.value for charge in charges)
    spread = 0.6 if charges[-1].category_id in FLEXIBLE_AMOUNT_CATEGORIES else 0.25
    similar = sum(1 for charge in charges if abs(charge.value - typical) <= typical * spread)
    return interval if similar / len(charges) >= 0.75 else None


def _price_change(charges: List[Movement]) -> Optional[Dict[str, Any]]:
    """Aumento fra l'importo attuale e quello stabile (almeno due addebiti uguali) che lo precedeva."""
    values = [charge.value for charge in charges]
    if len(values) < 3:
        return None
    current = values[-1]
    index = len(values) - 1
    while index > 0 and abs(values[index - 1] - current) <= 0.01:
        index -= 1
    if index < 2 or abs(values[index - 1] - values[index - 2]) > 0.01:
        return None
    previous = values[index - 1]
    if current <= previous * 1.02 or (charges[-1].day - charges[index].day).days > 365:
        return None
    return {"from": _round(previous), "to": _round(current), "since": charges[index].day.isoformat()}


def find_recurring(
    spending: List[Movement], rules: Dict[str, Dict[str, Any]], ym: YearMonth, covered_until: date
) -> List[Dict[str, Any]]:
    by_merchant: Dict[str, List[Movement]] = {}
    for movement in spending:
        if movement.day <= covered_until:
            by_merchant.setdefault(movement.merchant, []).append(movement)

    result: List[Dict[str, Any]] = []
    for merchant in sorted(set(by_merchant) | {name for name, rule in rules.items() if rule["status"] == "confirmed"}):
        rule = rules.get(merchant)
        if rule and rule["status"] == "ignored":
            continue
        charges = by_merchant.get(merchant, [])
        if rule:
            interval = max(int(rule["interval_months"] or 1), 1)
            amount = rule["expected_amount"]
            if amount is None:
                amount = median(charge.value for charge in charges[-3:]) if charges else 0.0
        else:
            detected = _detect_interval(charges)
            if detected is None:
                continue
            interval = detected
            typical = median(charge.value for charge in charges)
            last_value = charges[-1].value
            amount = last_value if abs(last_value - typical) <= typical * 0.25 else typical
        amount = float(amount or 0.0)
        if amount <= 0:
            continue
        last = charges[-1].day if charges else None
        category_id = (rule or {}).get("category_id") or (charges[-1].category_id if charges else "unknown")
        # Senza addebiti da più di un giro e mezzo la ricorrenza è probabilmente finita.
        active = bool(rule and last is None) or bool(last and (covered_until - last).days <= interval * 30.44 * 1.5)
        paid_this_month = any(charge.ym == ym for charge in charges)
        due = False
        if active and not paid_this_month:
            if last is not None:
                due_month = _shift((last.year, last.month), interval)
                due = due_month <= ym
            else:
                due = interval == 1
        result.append(
            {
                "merchant": merchant,
                "category_id": category_id,
                "label": get_category_label(category_id),
                "amount": _round(amount),
                "interval_months": interval,
                "monthly_cost": _round(amount / interval),
                "annual_cost": _round(amount * 12 / interval),
                "paid_last_12_months": _round(
                    sum(charge.value for charge in charges if (covered_until - charge.day).days < 365)
                ),
                "charges": len(charges),
                "last_date": last.isoformat() if last else None,
                "confirmed": bool(rule),
                "active": active,
                "paid_this_month": paid_this_month,
                "due_this_month": due,
                "price_change": _price_change(charges),
            }
        )
    result.sort(key=lambda item: (not item["active"], -item["annual_cost"], item["merchant"].lower()))
    return result


def _total(movements: Iterable[Movement]) -> float:
    return sum(movement.value for movement in movements)


def _average(values: List[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _savings_of(movements: List[Movement], ym: YearMonth) -> Dict[str, Any]:
    in_month = [movement for movement in movements if movement.ym == ym]
    income = _total(m for m in in_month if m.kind == "income")
    spent = _total(m for m in in_month if m.kind == "spend")
    left = income - spent
    return {
        "month": _month_key(ym),
        "income": _round(income),
        "spent": _round(spent),
        "left": _round(left),
        "rate": round(left / income, 4) if income > 0 else None,
        "set_aside": _round(_total(m for m in in_month if m.kind == "saved")),
        "has_data": bool(in_month),
    }


def _compare_categories(
    now: List[Movement], before: Dict[YearMonth, List[Movement]]
) -> List[Dict[str, Any]]:
    months = len(before)
    past = [movement for rows in before.values() for movement in rows]
    result = []
    for category_id in {m.category_id for m in now} | {m.category_id for m in past}:
        now_rows = [m for m in now if m.category_id == category_id]
        past_rows = [m for m in past if m.category_id == category_id]
        spent = _total(now_rows)
        average = _total(past_rows) / months if months else None
        drivers = []
        if average is not None:
            for merchant in {m.merchant for m in now_rows}:
                merchant_now = _total(m for m in now_rows if m.merchant == merchant)
                merchant_avg = _total(m for m in past_rows if m.merchant == merchant) / months
                if merchant_now - merchant_avg >= 5:
                    drivers.append(
                        {
                            "merchant": merchant,
                            "spent": _round(merchant_now),
                            "average": _round(merchant_avg),
                            "delta": _round(merchant_now - merchant_avg),
                        }
                    )
            drivers.sort(key=lambda item: (-item["delta"], item["merchant"].lower()))
        result.append(
            {
                "category_id": category_id,
                "label": get_category_label(category_id),
                "spent": _round(spent),
                "average": None if average is None else _round(average),
                "delta": None if average is None else _round(spent - average),
                "change": round((spent - average) / average, 4) if average else None,
                "drivers": drivers[:3],
            }
        )
    result.sort(key=lambda item: (-(item["delta"] if item["delta"] is not None else item["spent"]), item["label"]))
    return result


def _small_purchases(
    variable: List[Movement], ym: YearMonth, through_day: int, baseline: List[YearMonth]
) -> Dict[str, Any]:
    small = [m for m in variable if m.value <= SMALL_PURCHASE_LIMIT]
    now = [m for m in small if m.ym == ym]
    monthly = [_total(m for m in small if m.ym == month) for month in baseline]
    same_days = [_total(m for m in small if m.ym == month and m.day.day <= through_day) for month in baseline]
    merchants = []
    for merchant in {m.merchant for m in now}:
        rows = [m for m in now if m.merchant == merchant]
        if len(rows) >= SMALL_PURCHASE_MIN_COUNT:
            merchants.append({"merchant": merchant, "count": len(rows), "total": _round(_total(rows))})
    merchants.sort(key=lambda item: (-item["total"], item["merchant"].lower()))
    average = _average(monthly) if baseline else None
    return {
        "limit": SMALL_PURCHASE_LIMIT,
        "count": len(now),
        "total": _round(_total(now)),
        "average_same_days": _round(_average(same_days)) if baseline else None,
        "average_month": None if average is None else _round(average),
        "annual_estimate": None if average is None else _round(average * 12),
        "merchants": merchants[:6],
    }


def _forecast(
    variable: List[Movement],
    recurring: List[Dict[str, Any]],
    spent: float,
    income: float,
    ym: YearMonth,
    coverage: Dict[str, Any],
    baseline: List[YearMonth],
) -> Optional[Dict[str, Any]]:
    if coverage["complete"] or not coverage["covered_day"] or not baseline:
        return None
    day = coverage["covered_day"]
    after = [_total(m for m in variable if m.ym == month and m.day.day > day) for month in baseline]
    due = [
        {"merchant": item["merchant"], "amount": item["amount"]}
        for item in recurring
        if item["due_this_month"]
    ]
    due_total = sum(item["amount"] for item in due)
    base = spent + due_total
    return {
        "covered_day": day,
        "spent_so_far": _round(spent),
        "recurring_due": due,
        "recurring_due_total": _round(due_total),
        "variable_after_average": _round(_average(after)),
        "expected": _round(base + _average(after)),
        "low": _round(base + min(after)),
        "high": _round(base + max(after)),
        "income_so_far": _round(income),
        "left_if_income_stops": _round(income - base - _average(after)),
    }


def _starting_points(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Le voci con più peso, in euro al mese. Descrive i dati, non prescrive tagli."""
    points: List[Dict[str, Any]] = []
    rising = [
        row
        for row in result["categories"]
        if row["category_id"] != "unknown"
        and row["delta"] is not None
        and row["delta"] >= 15
        and (row["change"] is None or row["change"] >= 0.15)
    ]
    for row in rising[:2]:
        driver = row["drivers"][0] if row["drivers"] else None
        points.append(
            {
                "kind": "category",
                "category_id": row["category_id"],
                "title": f"{row['label']} sopra la tua media",
                "monthly": row["delta"],
                "driver": driver["merchant"] if driver else None,
            }
        )
    subscriptions = [
        item for item in result["recurring"] if item["active"] and item["category_id"] == "subscriptions"
    ]
    if subscriptions:
        points.append(
            {
                "kind": "recurring",
                "title": f"{len(subscriptions)} abbonament{'o' if len(subscriptions) == 1 else 'i'} attiv{'o' if len(subscriptions) == 1 else 'i'}",
                "monthly": _round(sum(item["monthly_cost"] for item in subscriptions)),
                "annual": _round(sum(item["annual_cost"] for item in subscriptions)),
            }
        )
    small = result["small_purchases"]
    if small["average_month"] and small["average_month"] >= 15:
        points.append(
            {
                "kind": "small",
                "title": f"Piccole spese fino a {SMALL_PURCHASE_LIMIT:.0f} €",
                "monthly": small["average_month"],
                "annual": small["annual_estimate"],
            }
        )
    points.sort(key=lambda item: -item["monthly"])
    return points[:4]


def _cleanup(in_month: List[Movement]) -> Dict[str, Any]:
    unknown = [m for m in in_month if m.kind == "spend" and m.category_id == "unknown"]
    outgoing = [m for m in in_month if m.kind == "transfer" and m.amount < 0]
    refunds = [m for m in in_month if m.kind == "refund"]
    return {
        "unknown_count": len(unknown),
        "unknown_total": _round(_total(unknown)),
        "transfers_count": len(outgoing),
        "transfers_total": _round(_total(outgoing)),
        "transfers": [
            {"date": m.day.isoformat(), "merchant": m.merchant, "amount": _round(m.value)} for m in outgoing[:10]
        ],
        "refunds_count": len(refunds),
        "refunds_total": _round(_total(refunds)),
    }


def analyze_month(conn, year: int, month: int, today: Optional[date] = None) -> Dict[str, Any]:
    ym = (int(year), int(month))
    today = today or date.today()
    rules = load_rules(conn)
    movements = load_movements(conn, rules)
    in_month = [m for m in movements if m.ym == ym]
    if not in_month:
        return {"year": ym[0], "month": ym[1], "has_data": False}

    coverage = _coverage(movements, ym, today)
    through_day = coverage["covered_day"]
    covered_until = date(ym[0], ym[1], through_day)
    baseline = _baseline_months(movements, ym)

    spending = [m for m in movements if m.kind == "spend"]
    recurring = find_recurring(spending, rules, ym, covered_until)
    recurring_names = {item["merchant"] for item in recurring}
    variable = [m for m in spending if m.merchant not in recurring_names]

    now = [m for m in spending if m.ym == ym]
    before = {
        month_key: [m for m in spending if m.ym == month_key and (coverage["complete"] or m.day.day <= through_day)]
        for month_key in baseline
    }
    savings_now = _savings_of(movements, ym)
    baseline_savings = [_savings_of(movements, month_key) for month_key in baseline]
    average_before = _average([_total(rows) for rows in before.values()]) if baseline else None

    # Base del simulatore: spesa variabile media per categoria nei mesi interi.
    simulator_months = baseline or ([ym] if coverage["complete"] else [])
    simulator = []
    for category_id in {m.category_id for m in variable if m.ym in simulator_months}:
        monthly = _total(
            m for m in variable if m.category_id == category_id and m.ym in simulator_months
        ) / len(simulator_months)
        if monthly >= 5:
            simulator.append(
                {"category_id": category_id, "label": get_category_label(category_id), "monthly": _round(monthly)}
            )
    simulator.sort(key=lambda item: -item["monthly"])

    result: Dict[str, Any] = {
        "year": ym[0],
        "month": ym[1],
        "has_data": True,
        "coverage": coverage,
        "baseline_months": [_month_key(month_key) for month_key in sorted(baseline)],
        "summary": {
            **savings_now,
            "average_spent": None if average_before is None else _round(average_before),
            "recurring_spent": _round(_total(m for m in now if m.merchant in recurring_names)),
            "variable_spent": _round(_total(m for m in now if m.merchant not in recurring_names)),
        },
        "history": [_savings_of(movements, _shift(ym, -back)) for back in range(HISTORY_MONTHS - 1, -1, -1)],
        "categories": _compare_categories(now, before),
        "recurring": recurring,
        "small_purchases": _small_purchases(variable, ym, through_day, baseline),
        "forecast": _forecast(
            variable, recurring, _total(now), savings_now["income"], ym, coverage, baseline
        ),
        "simulator": {
            "months": [_month_key(month_key) for month_key in sorted(simulator_months)],
            "categories": simulator,
            "average_income": _round(_average([row["income"] for row in baseline_savings])) if baseline else None,
            "average_left": _round(_average([row["left"] for row in baseline_savings])) if baseline else None,
        },
        "cleanup": _cleanup(in_month),
    }
    result["starting_points"] = _starting_points(result)
    return result
