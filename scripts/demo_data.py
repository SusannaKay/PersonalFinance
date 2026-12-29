"""Creates a database with invented transactions, to try the app without your own data.

    python scripts/demo_data.py demo.db
"""
from __future__ import annotations

import os
import random
import sys
from datetime import date, timedelta
from pathlib import Path

MONTHS = 12


def build_rows(today: date) -> list[tuple[str, str, str, float, str, str]]:
    rng = random.Random(7)
    rows = []

    def add(day: date, name: str, amount: float, category: str, kind: str | None = None) -> None:
        if day <= today:
            kind = kind or ("income" if amount > 0 else "expense")
            rows.append((day.isoformat(), name.upper(), name, round(amount, 2), category, kind))

    first = date(today.year, today.month, 1)
    months = []
    for _ in range(MONTHS):
        months.insert(0, first)
        first = (first - timedelta(days=1)).replace(day=1)

    for index, start in enumerate(months):
        last = index == MONTHS - 1

        def on(day: int, start: date = start) -> date:
            return start.replace(day=day)

        def anywhere() -> date:
            return on(rng.randint(1, 28))

        add(on(1), "Stipendio Rossi SRL", 1650, "work")
        add(on(3), "Affitto Via Verdi", -620, "housing")
        add(on(5), "Musica Plus", -12.99 if index >= 8 else -10.99, "subscriptions")
        add(on(12), "Cinema Casa", -13.99, "subscriptions")
        add(on(17), "Nuvola Foto", -2.99, "subscriptions")
        add(on(22), "Palestra Centro", -39, "health")
        if index % 2:
            add(on(20), "Energia Luce", -rng.uniform(58, 88), "housing")
        if index % 3 == 2:
            add(on(10), "Giroconto Conto Deposito", -200, "unknown")
        if index == 3:
            add(on(6), "Assicurazione Auto", -410, "car")
        for day in (3, 10, 17, 24):
            add(on(day), "Supermercato Sole", -rng.uniform(38, 68), "groceries")
        for _ in range(14 if last else 9):
            add(anywhere(), "Bar Angolo", -rng.uniform(1.3, 5.3), "ristoranti-delivery")
        for _ in range(7 if last else 3):
            name = rng.choice(["Pizzeria Forno", "Sushi Mio", "Consegne Veloci"])
            add(anywhere(), name, -rng.uniform(14, 36), "ristoranti-delivery")
        for _ in range(2):
            add(anywhere(), "Benzina Est", -rng.uniform(25, 45), "car")
        if index in (2, 6, 11):
            add(on(8), "Negozio Scarpe", -rng.uniform(70, 120), "shopping")
    return rows


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Usage: python scripts/demo_data.py demo.db")
    target = Path(sys.argv[1]).resolve()
    if target.exists():
        sys.exit(f"{target} already exists: choose another name.")
    os.environ["PERSONAL_FINANCE_DB_PATH"] = str(target)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import db

    today = date.today()
    db.bootstrap_db()
    rows = build_rows(today)
    conn = db.get_connection()
    conn.executemany(
        """
        INSERT INTO transactions (
            date, merchant_raw, merchant_clean, amount, category_id, transaction_type, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        rows,
    )
    conn.commit()
    conn.close()
    db.update_app_settings(account_holder="Mario Rossi", payday_day=27)
    db.upsert_recurring_rule("Assicurazione Auto", expected_amount=410, category_id="car", interval_months=12)
    db.upsert_savings_objective(name="Viaggio in Giappone", target_amount=2500)
    db.add_objective_contribution(db.get_savings_objectives()[0]["id"], 640)
    for category, amount in (("ristoranti-delivery", 180), ("groceries", 260), ("car", 100)):
        db.upsert_category_budget(today.year, today.month, category, amount)
    print(f"{len(rows)} invented transactions in {target}")


if __name__ == "__main__":
    main()
