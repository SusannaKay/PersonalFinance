# Web App – Snapshot versione attuale

## Descrizione sintetica
- Dashboard locale per normalizzare estratti conto multi-banca, assegnare categorie e visualizzare budget, trend e insight AI in una sola pagina.
- Utente principale: persona che gestisce le proprie finanze (scenario “Amy”), con dati salvati in SQLite sul proprio computer.
- Output concreto: CSV pulito (`output/merged_clean.csv`), report HTML condivisibile, dashboard React con KPI/tabelle e insight comportamentali alimentati da AI.
- L’app offre sia una CLI (`src/main.py`) sia un’interfaccia web (frontend React) che parlano alla stessa API FastAPI.
- I moduli AI (merchant cleaner, behavior/recap, tag suggestion) sono opzionali e lavorano solo se configurati; la UI attuale non espone tagging o suggerimenti AI.

## Funzionalità principali
- **Ingestion & normalizzazione** (`src/ingestion.py`, `src/ingestion_paypal.py`, `/clean`): input da CSV/XLS/PayPal; output DataFrame normalizzato con colonne logiche (`date`, `merchant_raw`, `amount`, ecc.) pronto per cleaning/reporting.
- **Pulizia merchant** (`src/merchant_cleaner.py`, `ai_merchant_mapper.py`): prende `merchant_raw`, rimuove prefissi/rumore, applica pattern e, se necessario, interpella l’AI per suggerire un nome leggibile; output `merchant_clean` e punteggio di leggibilità.
- **Assegnazione categorie** (`src/category_assigner.py`): usa override, storico, keyword e una knowledge base locale (`config/merchant_category_hints.json`); in ultimo prova un matching fuzzy con merchant simili; output `category_id` + label per ogni transazione senza ricorrere ad AI.
- **Persistenza e gestione categorie/tag** (`db.py` + API): salva transazioni pulite su SQLite, permette override dei merchant (`/merchants/reassign`), cancellazione (`DELETE /transactions/{id}`), CRUD categorie (`/categories`), bulk update categorie (`/transactions/bulk-category`) e tagging via API (`/transactions/{id}/tags`).
- **Dashboard React** (`frontend/src/App.tsx`): mostra riepilogo mensile (`/summary/monthly`), highlight, KPI budget/actual, top merchant, grafico trend categoria, drilldown merchant/transazioni con riassegnazione e bulk update, card data quality e modale upload.
- **Insight AI** (`/behavior/insights-completi`, `/behavior/monthly/ai-overview`, `/behavior/monthly/ai-overview/checklist`): produce KPI e pattern a 3 mesi, micro-azioni e un recap AI con checklist persistente.

## Flusso utente
1. L’utente apre la dashboard (`npm run dev`): `App` carica subito il riepilogo mese corrente (`GET /summary/monthly`) e popola highlight, KPI e budget.
2. Se mancano dati, apre il modale “Azioni rapide” e carica CSV/XLS (`POST /clean`); il backend esegue ingestion → cleaning → categorizzazione → salvataggio DB.
3. La card “Data quality” mostra sample, breakdown e link a `report.html`/CSV serviti da `/output`.
4. Le tabelle Budget permettono di scegliere una categoria: la UI richiama `/summary/monthly/category-merchants` + `/summary/monthly/category-transactions`, mostra merchant principali, feed transazioni e grafico mensile della categoria; da qui può riassegnare merchant o applicare bulk update su transazioni.
5. Può eliminare transazioni errate (`DELETE /transactions/{id}`) e vedere tutte le transazioni del mese con “Vedi transazioni”.
6. La tab Insight genera KPI e pattern (`/behavior/insights-completi`) e un recap AI con checklist spuntabile (`/behavior/monthly/ai-overview` + PATCH checklist).
7. Settings permette CRUD categorie e budget locali, propagando le modifiche via API.

## Architettura ad alto livello
- **Frontend**: SPA React/Vite (TypeScript) con componenti modularizzati (`DashboardHeader`, `HeroMonthlySummaryCard`, `CategoriesOverview`, `BottomPanel`, `CategoryTrendChart`, `InsightDashboard`, `CategoriesSettingsPage`). Stato principalmente in `App.tsx`; budget categorie in `localStorage`; checklist AI salvate via API.
- **Backend**: FastAPI (`src/api.py`) che orchestra ingestion, cleaning, categorizzazione, reporting, analytics e gestione categorie/merchant/tag. Tutta la logica è in moduli `src/*.py`; `run_api.py` lancia Uvicorn.
- **Database**: SQLite (`bank_cleaner.db`) con tabelle `transactions`, `categories`, `tags`, `transaction_tags`, `merchant_category_overrides`, `monthly_ai_overview`. Gli helper in `db.py` centralizzano inserimenti, deduplica e override.
- **Servizi esterni**: opzionale OpenAI (chat completions) per pulire merchant (`ai_merchant_mapper`), generare insight/comportamento/recap (`ai_behavior_insights`, `ai_monthly_*`) e suggerire tag (`ai_tag_suggester`). Richiede `OPENAI_KEY` e modelli configurati.
- **Artefatti**: CSV normalizzati e `report.html` salvati su disco (`output/`) e serviti via `/output/*`.

## Dati gestiti
- **Transazioni**: campi principali `date`, `merchant_raw`, `merchant_clean`, `amount`, `currency`, `account`, `category_id`, `source_file`, `tags[]`. Le colonne pulite rispettano `LOGICAL_COLUMNS` di `src/schema_logical.py`.
- **Categorie**: mappa `CATEGORIES` in `db.py` (id string + label italiano) più override utente salvati in `merchant_category_overrides`. La UI gestisce budget per categoria in `localStorage`.
- **Tag**: tabella `tags` con flag `archived`, join `transaction_tags` per le associazioni; API disponibili ma non usate dalla UI attuale.
- **Output file**: `output/output_merged_raw.csv`, `output/merged_clean.csv`, `output/report.html`.
- **Insights**: strutture JSON con metriche (`total_income`, `by_category`, bucket essenziali/discrezionali/crescita, zero-spend days), trend a 3 mesi, testi AI (summary, pattern, micro-azioni) e recap con checklist persistita in DB.

## Metriche o risultati chiave
- **Readability**: `CleanResponse` fornisce `readable_merchants` e `readable_ratio` (target ≥ 90%) calcolati da `merchant_cleaner.is_readable`.
- **Budget/KPI**: `MonthlySummary` ritorna `total_income`, `total_expenses`, `net`, breakdown per categoria/tag, top merchant; la UI calcola highlight, breakdown donut e progress bar su questi dati e sui budget locali.
- **Behavior analytics** (`analytics.py`): calcola bucket Essenziali/Discrezionali/Crescita, giorni con spesa, zero-spend days, weekend vs weekday, max spend day, trend a 3 mesi e delta rispetto alla media.
- **Checklist AI**: `PATCH /behavior/monthly/ai-overview/checklist` salva lo stato dei checkbox (micro-azioni e focus) per mese/anno.
- **Override count**: `POST /merchants/reassign` e `POST /transactions/bulk-category` indicano quante transazioni sono state riallineate.

## Limitazioni attuali
- Deployment pensato solo per uso locale: niente autenticazione, rate limiting o multi-tenant; il DB SQLite e gli artefatti su disco non sono sicuri in ambienti condivisi.
- `/clean` è sincrono e CPU-bound; file voluminosi bloccano l’intero worker e la UI mostra solo “Elaborazione…” senza progresso.
- I nomi dei file generati sono statici (`merged_clean.csv`, `report.html`), quindi ogni run sovrascrive la precedente senza versioning.
- URL API, palette, net worth base e copy (“Ben tornata, Amy!”) sono hardcoded; i budget categoria sono solo sul client.
- Il componente `App` accentra molta logica e non c’è router; estendere la UI o introdurre store condiviso richiede refactoring.
- Tagging e suggerimenti AI esistono lato API ma non sono disponibili in UI; la tabella categorie non mostra tipo/metriche perché l’API non li restituisce.
- Gli endpoint AI dipendono da OpenAI: senza chiavi valide tornano fallback, senza spiegazioni dettagliate in UI.
- La deduplica delle transazioni si basa su signature `date+amount+merchant+account`; non sono gestiti hash file o import idempotenti per casi limite.

## Idee future / backlog (solo TODO esistenti)
- Non sono presenti TODO o commenti di backlog nel codice attuale; eventuali idee future dovranno essere aggiunte esplicitamente in seguito.
