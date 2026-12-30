# Personal Finance

A Mac app that reads your bank statements, sorts every transaction into categories and shows where the money goes. No account, no cloud: everything stays on your Mac.

I wanted to know what I spend without typing every coffee into an app and without giving my bank login to anyone. Banks already let you download your transactions as a file, so this app starts from there.

![The dashboard: payday, the month at a glance, budgets and a calendar with the daily balance](docs/dashboard.png)

*The screenshots show invented data.*

> **The interface is in Italian.** It started as an app for myself. Translations are welcome: see [Translating the interface](#translating-the-interface).

---

## Features

- **Import** statements in CSV or Excel format from any bank, plus PayPal exports. The app works out which column is the date, the description and the amount, asks when it isn't sure, and remembers the answer for the next file
- **Clean merchant names**: `PAGAMENTO CON CARTA - CARTA*0000 … SUMUP *FORNO ROSSI` becomes `Forno Rossi`
- **Automatic categories**, which learn from your corrections: move a merchant to another category once and the next imports follow
- **No duplicates**: import the same statement twice, or two that overlap, and each transaction is saved once
- **Dashboard** (*Dashboard*): the month at a glance, days to payday, budgets running hot, and a calendar with the balance of each day
- **Planning** (*Pianificazione*): monthly budgets, recurring costs, savings goals, and light cuts to reach a spending target
- **Analysis** (*Analisi*): comparison with your own average, subscriptions and price increases, small purchases, end-of-month forecast, and a simulator to see what a cut would leave you

![The analysis page: what was spent, compared with the average, and where to start](docs/analysis.png)

---

## Install it on your Mac

You need:

- a Mac with Apple Silicon, macOS 12 or newer
- [Node.js](https://nodejs.org) 20.19+ or 22.12+
- Apple's command line tools: `xcode-select --install`

```bash
git clone https://github.com/SusannaKay/PersonalFinance.git
cd PersonalFinance
bash mac_app/build_app.sh
```

The script compiles the interface, downloads its own copy of Python (checked against a known fingerprint) and puts `Personal Finance.app` in Applications. It takes a few minutes and needs internet; after that the app works offline.

To update, run `git pull` and the same script again. Your data is not touched.

To uninstall, delete the app and `~/Library/Application Support/PersonalFinance`.

---

## Importing your statements

1. Download the transactions from your bank as CSV or Excel.
2. In the app, press **+ Importa** and choose one or more files.
3. The first time you use a new layout, check the columns the app picked. Date, description and amount are required; currency and account can stay empty.

What works:

| File | Notes |
|---|---|
| CSV | comma-separated, UTF-8, column names in the first row |
| `.xlsx` | first sheet, column names in the first row |
| `.xls` | only the ones that are really an HTML table or a CSV, as many banks export them |
| PayPal | the CSV activity report in English; only completed purchases and refunds are read |

Amounts can be written in the Italian way (`1.234,56`) or the English way (`1,234.56`), in a single column with a minus sign for expenses. Dates can be `2026-03-01`, `01/03/2026` or `01-03-2026`.

By default the rows of your bank statement that just say *PayPal* are skipped, because the details are in the PayPal file.

### Transfers between your own accounts

Moving money from one of your accounts to another is neither income nor spending. Banks have no single wording for it, so the app looks for the common ones (*giroconto*, *conto deposito*, *Revolut*…). For bank transfers that carry your name, write it in **Settings → Nome sul conto**.

The Dashboard lists what it left out. If it missed a transfer, move it to the category *Investimenti & Risparmio*, which is not counted as spending either. If it left out a real expense that repeats, confirm it in **Pianificazione → Ricorrenze**.

### Your own merchants

Correcting a category in the app is usually enough. If you want to teach it names and categories in advance, copy the examples in [`config/`](config) and edit them:

- `merchant_names.json`: text found in the statement → name to show
- `merchant_category_hints.json`: text found in the statement → category id (the ids are in [`db/__init__.py`](db/__init__.py))

The app reads them from `~/Library/Application Support/PersonalFinance/config`. In development they go in `config/`, where git ignores them.

---

## How the numbers are calculated

The Analysis page is plain arithmetic on your transactions, in [`src/spending_analysis.py`](src/spending_analysis.py). You can redo every figure by hand. What counts as spending or income is decided in one place, [`db/movements.py`](db/movements.py), for the whole app.

- **Spending** is every outgoing amount, except transfers between your own accounts and the category *Investimenti & Risparmio*. **Income** leaves out transfers and refunds. The page lists what it left out.
- **Your average** covers up to 3 previous months with data, looking back 6 at most. If the month is still open, only the same days of those months count.
- **Recurring costs** are charges from the same merchant at regular intervals (from monthly to yearly) and with similar amounts, plus the ones you confirm. One that skips a turn and a half is considered over. A price increase is reported when at least two equal charges are followed by a higher one.
- **Small purchases** are non-recurring ones up to €10. The yearly figure is your monthly average times 12.
- **The end-of-month forecast** adds up what you have spent, the recurring costs still due, and what you usually spend in the remaining days. The range comes from the lightest and the heaviest of the months in the average.

---

## Privacy

- Your data lives in one SQLite file: `~/Library/Application Support/PersonalFinance/bank_cleaner.db`. To back it up, copy the folder.
- The app makes no network requests: no analytics, no external services. Only the build script goes online, to download its components.
- The window talks to a small server inside the app that listens only on `127.0.0.1`, on a different port each time, and stops when you close the window.
- The database is not encrypted. Anyone who can use your Mac account can read it, so keep FileVault on.
- Each import also saves a cleaned CSV and an HTML report in the `output` folder next to the database. You can delete them.

---

## Development

You need Python 3.12 or newer and Node.js. This part also works on Linux.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
(cd frontend && npm ci)
```

Try it with invented data:

```bash
python scripts/demo_data.py demo.db
PERSONAL_FINANCE_DB_PATH=demo.db ./start-dev.sh
```

`start-dev.sh` starts the API on `http://127.0.0.1:8001` (interactive docs at `/docs`) and the interface on `http://127.0.0.1:5173`, both with auto-reload. Without `PERSONAL_FINANCE_DB_PATH` the database is `bank_cleaner.db` in the project folder. Settings can also go in a `.env` file: see [`.env.example`](.env.example).

Before opening a pull request:

```bash
python -m pytest
ruff check .
(cd frontend && npm run lint && npm run build)
```

The API has no login. Don't expose it outside your computer.

### Translating the interface

There is no translation system yet, and adding one would be a great first contribution. The Italian texts are in:

- `frontend/src/App.tsx` and `frontend/src/components/`: pages, buttons, messages
- `frontend/src/utils/formatting.ts`: month names, number and currency format
- `db/__init__.py`: names of the default categories
- `src/spending_analysis.py` and `db/budgets.py`: sentences written by the analysis and the budget suggestions
- `mac_app/`: messages of the build script

The words used to recognise transfers, refunds and categories are Italian too (`db/__init__.py`, `src/category_assigner.py`). Keywords for other countries are welcome.

### Project structure

```text
PersonalFinance/
├── src/                      import, analysis and API
│   ├── ingestion.py          reads CSV, Excel and HTML statements
│   ├── ingestion_paypal.py   PayPal exports
│   ├── merchant_cleaner.py   readable merchant names
│   ├── category_assigner.py  rules, history, keywords
│   ├── spending_analysis.py  the Analysis page
│   ├── report.py             HTML report of each import
│   └── routers/              one module per group of endpoints
├── db/                       SQLite schema and queries, one module per topic
├── analytics.py              monthly summary for the dashboard
├── frontend/                 interface: React, TypeScript, Vite
├── mac_app/                  window, launcher and build script of the Mac app
├── config/                   examples for your own merchants
├── scripts/demo_data.py      invented data
└── tests/
```

---

## Things to know

- **Built for Italian banks and euros.** Other statements import fine, but the automatic categories know mostly Italian merchants, and amounts are always shown in euros.
- **Mac with Apple Silicon only** for the packaged app. The development version runs wherever Python and Node.js do.
- **Not signed with an Apple developer account.** Built on your own Mac it opens normally. Copied to another Mac, macOS may refuse to open it: build it there instead.
- I built it with a lot of help from AI, which wrote much of the code. The app itself uses no AI.
- It describes your spending. It is not financial advice.

---

## License

[MIT](LICENSE)
