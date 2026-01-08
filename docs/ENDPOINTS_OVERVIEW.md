# API Endpoints – Stato attuale

## Stack backend
- **Framework**: FastAPI (`src/api.py`) con avvio tramite `uvicorn` (`run_api.py`). Tutte le rotte sono definite nello stesso modulo, senza `APIRouter` separati.
- **Pipeline interne**: Pandas gestisce il caricamento/normalizzazione dei CSV (`src/ingestion*.py`). La categorizzazione passa da `category_assigner.py`, la pulizia merchant da `merchant_cleaner.py`, il reporting da `report.py`.
- **Persistenza**: SQLite (`bank_cleaner.db`) tramite helper in `db.py` per transazioni, categorie, tag, override merchant e overview AI mensili. I file generati sono salvati sotto `output/` e pubblicati via `StaticFiles`.
- **AI opzionale**: gli endpoint comportamento/recap/tag suggestion usano OpenAI se `OPENAI_KEY` e modello sono configurati; in assenza ritornano fallback testuali.

## Mappa degli endpoint

### Health & diagnostica
- `GET /health` – echo `{"status": "ok"}` per verifica base e CORS.

### Summary & budgeting
- `GET /summary/monthly` – riepilogo mese (entrate/uscite, KPI, breakdown per categoria/tag, top merchant).
- `GET /summary/monthly/category-merchants` – merchant principali per una categoria.
- `GET /summary/monthly/category-transactions` – transazioni dettagliate di una categoria per anno/mese.
- `GET /categories/{category_id}/monthly-trend` – andamento mensile della categoria per l’anno richiesto (usato dal grafico Recharts).

### Insight & behavior AI
- `GET /behavior/insights-completi` – insight comportamentali + trend a 3 mesi e delta vs media.
- `GET /behavior/monthly/ai-overview` – genera/recupera recap AI mensile (insight brevi + focus + micro-azioni); supporta `force_refresh`.
- `PATCH /behavior/monthly/ai-overview/checklist` – salva lo stato dei checkbox del recap AI.
- `GET /behavior/monthly` e `GET /behavior/monthly/insights` – versioni più raw/sintetiche delle metriche (non usate dalla UI attuale).

### Categorie & tassonomia
- `GET /categories` – lista categorie correnti (id + label).
- `POST /categories` – crea una nuova categoria.
- `PUT /categories/{category_id}` – rinomina una categoria esistente.
- `DELETE /categories/{category_id}` – rimuove una categoria.
- `GET /tags` – tag attivi con conteggio d’uso (non consumato dalla UI attuale).

### Transazioni & azioni
- `POST /merchants/reassign` – imposta override di categoria per un merchant e riallinea le transazioni esistenti.
- `POST /transactions/bulk-category` – cambia categoria a una lista di transazioni (e persiste la regola).
- `DELETE /transactions/{transaction_id}` – elimina una transazione.
- `GET /transactions/{tx_id}/tag-suggestions`, `POST/DELETE /transactions/{transaction_id}/tags` – ciclo di vita dei tag/suggerimenti AI (non usati dalla UI attuale).

### Cleaning & upload
- `POST /clean` – accetta uno o più file `UploadFile`, lancia la pipeline di normalizzazione e genera CSV/report.
- `GET /output/{file}` – statico; espone gli artefatti creati da `/clean`.

## Dettaglio endpoint principali

### [POST] /clean
- **Descrizione**: carica uno o più file di estratto conto, li normalizza (`load_and_normalize`), pulisce i merchant, calcola categorie, produce metriche di qualità, salva CSV/HTML e inserisce nel DB.
- **Input/query params**: nessuno; richiede form-data.
- **Body**: multipart `files[]` (`UploadFile` CSV/XLS/XLSX/HTML).
- **Output**: `CleanResponse` con contatori (`total_transactions`, `readable_merchants`, `readable_ratio`), `category_summary`, `sample`, `report_url`/`csv_url`, `inserted`/`skipped`.
- **Errori tipici**: `400` se nessun file o nessuna transazione, `500` per errori IO/DB (generazione CSV/report loggata ma non blocca).
- **Usato da**: modale “Azioni rapide” e card “Data quality” della dashboard.

### [GET] /summary/monthly
- **Descrizione**: aggrega transazioni per mese e restituisce KPI per la dashboard.
- **Parametri**: `year`, `month` (1–12).
- **Output**: `MonthlySummary` (`total_income`, `total_expenses`, `net`, `by_category`, `by_tag`, `top_merchants`).
- **Usato da**: highlight, hero KPI, tabelle budget, breakdown donut, top merchant.

### [GET] /summary/monthly/category-merchants
- **Descrizione**: classifica merchant della categoria selezionata per anno/mese.
- **Parametri**: `year`, `month`, `category_id`.
- **Output**: `CategoryMerchantsResponse` con lista `{merchant_clean, amount_sum, transactions_count, merchant_raw_samples[]}`.
- **Usato da**: tabella merchant nel drilldown categoria.

### [GET] /summary/monthly/category-transactions
- **Descrizione**: tutte le transazioni della categoria selezionata per anno/mese (senza paginazione).
- **Parametri**: `year`, `month`, `category_id`.
- **Output**: `CategoryTransactionsResponse` con `transactions[{id,date,merchant_clean,merchant_raw,amount,tags[]}]`.
- **Usato da**: feed transazioni e tabella “Dettaglio categoria”; anche per il caricamento “tutte le transazioni del mese”.

### [GET] /categories/{category_id}/monthly-trend
- **Descrizione**: ritorna la serie mensile (12 punti) della categoria per l’anno scelto.
- **Parametri**: `category_id`, `year`.
- **Output**: `CategoryMonthlyTrend {category_id, year, points[{month,amount}]}`.
- **Usato da**: `CategoryTrendChart` nel drilldown.

### [GET] /behavior/insights-completi
- **Descrizione**: calcola feature comportamentali del mese, trend a 3 mesi e genera insight/pattern AI.
- **Parametri**: `year`, `month`.
- **Output**: `BehaviorInsightsExtended` con `features`, `trend`, `insights`.
- **Usato da**: sezione Insight Dashboard per KPI e delta vs media.

### [GET] /behavior/monthly/ai-overview
- **Descrizione**: genera o recupera da DB un recap AI mensile (sintesi, pattern, focus, micro-azioni) più checklist.
- **Parametri**: `year`, `month`, `force_refresh` (bool).
- **Output**: `MonthlyAIOverviewResponse {insight, recap, checklist}`.
- **Usato da**: sezione Insight Dashboard per feed di insight e recap.

### [PATCH] /behavior/monthly/ai-overview/checklist
- **Descrizione**: salva lo stato dei checkbox per le micro-azioni e i focus del recap AI.
- **Parametri**: `year`, `month`.
- **Body**: `MonthlyChecklistBlock {micro_actions_done[], focus_done[]}`.
- **Usato da**: checkbox della sezione Insight Dashboard.

### [POST] /transactions/bulk-category
- **Descrizione**: aggiorna la categoria di un set di transazioni e persiste la regola.
- **Body**: `{"transaction_ids": [...], "category_id": "..."}`.
- **Output**: `BulkCategoryUpdateResponse` con conteggio `updated` e label categoria.
- **Usato da**: bulk update nella tabella transazioni del drilldown.

### [POST] /merchants/reassign
- **Descrizione**: crea/aggiorna override `merchant_clean -> category_id` e riallinea le transazioni esistenti.
- **Body**: `{"merchant_clean": "…", "category_id": "…"}`
- **Output**: `MerchantReassignResponse` con `updated_transactions`.
- **Usato da**: select “Sposta in…” nella tabella merchant.

## Note e TODO
- Nessuna autenticazione/autorizzazione: tutte le rotte sono pubbliche sul server locale.
- `/clean` è sincrono e blocca il worker; nessun indicatore di progresso lato API.
- I nomi dei file sotto `/output` sono statici (`merged_clean.csv`, `report.html`) e vengono sovrascritti a ogni run.
- Le rotte tag/suggerimenti AI esistono ma la UI attuale non le chiama; idem per `/behavior/monthly` in sola lettura.
- `GET /categories` non restituisce tipo/metriche delle categorie, quindi la UI mostra “—” in quelle colonne.
