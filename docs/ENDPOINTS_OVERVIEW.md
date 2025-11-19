# API Endpoints – Stato attuale

## Stack backend
- **Framework**: FastAPI (`src/api.py`) con avvio tramite `uvicorn` (`run_api.py`). Tutte le rotte sono registrate direttamente sull'istanza `app`.
- **Organizzazione router**: un unico modulo espone endpoints REST e definisce i `BaseModel` Pydantic per le risposte (`CleanResponse`, `MonthlySummary`, ecc.). Non vengono usati `APIRouter` separati.
- **Pipelines interne**: Pandas gestisce il caricamento/normalizzazione dei CSV (`src/ingestion.py`, `src/ingestion_paypal.py`). Il reporting usa `src/report.py`, la categorizzazione `src/category_assigner.py` e la pulizia merchant `src/merchant_cleaner.py`.
- **Persistenza**: SQLite (`bank_cleaner.db`) tramite helper in `db.py` per transazioni, categorie, tag e override dei merchant. I file generati sono salvati sotto `output/` e pubblicati via `StaticFiles`.
- **AI opzionale**: gli endpoint behavior/tag suggestion usano OpenAI se le variabili (`OPENAI_KEY`, `OPENAI_MODEL`, ecc.) sono settate; in mancanza ritornano fallback descrittivi.

## Mappa degli endpoint

### Health & diagnostica
- `GET /health` – risposta `{"status": "ok"}` per verificare l’uptime e il CORS.

### Summary & budgeting
- `GET /summary/monthly` – riepilogo mese (entrate/uscite, KPI, breakdown per categoria/tag e top merchant).
- `GET /summary/monthly/category-merchants` – merchant principali per una categoria, con somme e esempi di `merchant_raw`.
- `GET /summary/monthly/category-transactions` – elenco dettagliato delle transazioni appartenenti a una categoria, comprensivo di tag.

### Behavior & insight AI
- `GET /behavior/monthly` – metriche comportamentali grezze (usato per debug o pipeline interne).
- `GET /behavior/monthly/insights` – insight sintetici (summary, pattern, azioni) basati sulle metriche del mese.
- `GET /behavior/insights-completi` – insight completi con trend a 3 mesi e delta vs media.

### Metadata & tassonomia
- `GET /categories` – lista statica (id + label) delle categorie supportate.
- `GET /tags` – tag attivi con conteggio di utilizzo.

### Transazioni & tagging
- `GET /transactions/{tx_id}/tag-suggestions` – chiede all’AI di suggerire fino a 3 tag per la transazione.
- `POST /transactions/{transaction_id}/tags` – aggiunge un tag (creandolo se assente).
- `DELETE /transactions/{transaction_id}/tags` – rimuove un tag tramite query string `tag=`.
- `DELETE /transactions/{transaction_id}` – elimina definitivamente la transazione.

### Merchant & categorie
- `POST /merchants/reassign` – imposta un override di categoria per un merchant e aggiorna le transazioni esistenti.

### Cleaning & upload
- `POST /clean` – accetta uno o più file `UploadFile`, lancia la pipeline di normalizzazione, genera CSV/report, calcola metriche e opzionalmente salva sul DB.
- `GET /output/{file}` – statico; serve gli artefatti (`merged_clean.csv`, `report.html`) creati da `/clean`.

## Dettaglio endpoint principali

### [POST] /clean
- **Descrizione**: carica uno o più file di estratto conto, li normalizza (`load_and_normalize`), pulisce i merchant, calcola categorie, produce metriche di qualità e salva CSV/HTML/DB.
- **Input/query params**: nessuno; richiede form-data.
- **Body richiesto**: multipart `files[]` con uno o più `UploadFile` (CSV, XLS, XLSX o HTML leggibili da Pandas).
- **Output (success)**: `CleanResponse` con `total_transactions`, `readable_merchants`, `readable_ratio`, `category_summary` (lista `CategoryBreakdown`), `sample` (fino a 20 righe `CleanedRowSample`), url relativi `report_url`/`csv_url`, contatori `inserted`/`skipped`.
- **Errori tipici**: `400` se nessun file è presente, se non vengono trovate transazioni o se mancano colonne obbligatorie; `500` per errori interni/IO. La generazione di CSV/report fallita viene loggata ma non blocca la risposta.
- **Usato da**: sezione “Carica estratti e pulizia” e card “Data quality” di `App.tsx`.

### [GET] /summary/monthly
- **Descrizione**: aggrega transazioni per mese (`analytics.compute_behavior_features` + query SQLite) e restituisce KPI usati dalla dashboard.
- **Input/query params**: obbligatori `year` e `month` (1–12). Parametri invalidi generano `400`.
- **Body richiesto**: nessuno.
- **Output (success)**: `MonthlySummary` con `total_income`, `total_expenses`, `net`, `by_category` (array di `{category_id,label,amount_sum}`), `by_tag` (`{tag,amount_sum}`) e `top_merchants`.
- **Errori tipici**: `400` per mese fuori range o date non parseable; `500` per errori DB.
- **Usato da**: hero, summary panel, budget tables, donut, highlight, trend cards e tag insights in `App.tsx`.

### [GET] /summary/monthly/category-merchants
- **Descrizione**: per una categoria e un mese ritorna la classifica dei merchant (con totali e sample dei `merchant_raw` originali).
- **Input/query params**: `year`, `month`, `category_id` (validato contro `CATEGORIES` via `_normalize_category_id`).
- **Body richiesto**: nessuno.
- **Output (success)**: `CategoryMerchantsResponse` con `category_id`, `category_label`, lista `merchants[{merchant_clean,amount_sum,transactions_count,merchant_raw_samples[]}]`.
- **Errori tipici**: `400` su categoria sconosciuta o mese invalido.
- **Usato da**: tabella “Merchant” nel drilldown e dai menu di riassegnazione.

### [GET] /summary/monthly/category-transactions
- **Descrizione**: restituisce tutte le transazioni della categoria selezionata (per anno/mese) con tag già associati.
- **Input/query params**: `year`, `month`, `category_id`.
- **Body richiesto**: nessuno.
- **Output (success)**: `CategoryTransactionsResponse` con `transactions[{id,date,merchant_clean,merchant_raw,amount,tags[]}]`.
- **Errori tipici**: `400` per parametri invalidi; `500` per errori DB.
- **Usato da**: Transaction feed (card “Transactions”) e tabella “Dettaglio categoria”.

### [GET] /behavior/monthly/insights
- **Descrizione**: combina le metriche di `compute_behavior_features` con un prompting AI per ottenere summary/pattern/azioni.
- **Input/query params**: `year`, `month`.
- **Body richiesto**: nessuno.
- **Output (success)**: `BehaviorInsights` (`{year,month,features,insights}`) dove `insights` contiene `summary` + liste `patterns` e `suggestions`.
- **Errori tipici**: `400` per parametri invalidi; `500` o fallback se la chiamata OpenAI fallisce.
- **Usato da**: `BehaviorInsightsPanel`.

### [GET] /behavior/insights-completi
- **Descrizione**: estende l’endpoint precedente aggiungendo `trend` a 3 mesi (`compute_behavior_trend`) e insight arricchiti.
- **Input/query params**: `year`, `month`.
- **Body richiesto**: nessuno.
- **Output (success)**: `BehaviorInsightsExtended` con `features`, `trend` (array mensile + aggregati), `insights` arricchiti.
- **Errori tipici**: `400` per parametri invalidi; `500`/fallback se l’AI non risponde.
- **Usato da**: componente `InsightDashboard`.

### [GET] /transactions/{tx_id}/tag-suggestions
- **Descrizione**: recupera la transazione, costruisce un prompt (`ai_tag_suggester.build_tag_prompt`) e chiede all’AI fino a 3 tag consigliati.
- **Input/query params**: path `tx_id` (int > 0).
- **Body richiesto**: nessuno.
- **Output (success)**: `TagSuggestion` con `transaction_id`, `suggested_tags[]`, `reason`.
- **Errori tipici**: `404` se la transazione non esiste, `500` per errori AI (ritorna fallback vuoto).
- **Usato da**: pulsante “Suggerisci tag AI” nel transaction feed.

### [POST] /transactions/{transaction_id}/tags
- **Descrizione**: associa un tag (creandolo se necessario) alla transazione indicata.
- **Input/query params**: path `transaction_id`.
- **Body richiesto**: JSON `{"tag": "nome-tag"}` (obbligatorio, normalizzato e trim).
- **Output (success)**: `TransactionTagsResponse` con i tag correnti della transazione.
- **Errori tipici**: `400` se il tag è vuoto/duplicato; `404` se la transazione non esiste.
- **Usato da**: form “Aggiungi tag” nel feed.

### [DELETE] /transactions/{transaction_id}/tags
- **Descrizione**: rimuove il tag specificato (query string `tag=...`) dalla transazione.
- **Input/query params**: path `transaction_id`, query `tag`.
- **Body richiesto**: nessuno.
- **Output (success)**: `TransactionTagsResponse` aggiornato.
- **Errori tipici**: `400` se `tag` è mancante/vuoto.
- **Usato da**: chip cliccabili nel feed transazioni.

### [POST] /merchants/reassign
- **Descrizione**: crea/aggiorna un override persistente per `merchant_clean` → `category_id`, riallineando anche le transazioni esistenti.
- **Input/query params**: nessuno.
- **Body richiesto**: JSON `{"merchant_clean": "…", "category_id": "…"}`
- **Output (success)**: `MerchantReassignResponse` con `category_label` e numero di `updated_transactions`.
- **Errori tipici**: `400` se `merchant_clean` è vuoto o `category_id` non è riconosciuto.
- **Usato da**: tabella merchant nel drilldown (select “Sposta in…”).

### [DELETE] /transactions/{transaction_id}
- **Descrizione**: rimuove una transazione dal DB (DELETE diretto sulla tabella `transactions`).
- **Input/query params**: path `transaction_id` > 0.
- **Body richiesto**: nessuno.
- **Output (success)**: `{"transaction_id": ..., "deleted": true}`.
- **Errori tipici**: `400` se l’id non è valido, `404` se non esiste.
- **Usato da**: pulsanti “Elimina” nelle tabelle e nel feed.

## Endpoint interni / utilità
- `GET /health` viene usato per monitoraggio locale o test di CORS.
- `GET /behavior/monthly` restituisce solo il dizionario `features` ed è utile per debugging oppure per alimentare pipeline CLI senza passare dall’AI.
- Statico `GET /output/{filename}` (montato via `StaticFiles`) permette al frontend di scaricare il CSV pulito e il report HTML prodotti da `/clean`.

## Note e TODO
- Nessuna autenticazione/autorizzazione è presente: tutte le rotte sono accessibili da chiunque raggiunga il server locale.
- `/clean` esegue tutta la pipeline in modo sincrono e blocca la worker thread; per file molto grandi potrebbe essere necessario spostare la logica in un job asincrono o in un task queue.
- Gli endpoint behavior/tag dipendono da OpenAI: senza `OPENAI_KEY` tornano risposte fallback testuali ma comunque con `200`. È utile documentare questo comportamento lato UI.
- `GET /behavior/monthly` non ha `response_model`, quindi eventuali modifiche al payload potrebbero rompere client non tipizzati.
- `DELETE /transactions/{id}` esegue un hard delete; non c’è audit log o soft-delete oltre alla cascata `transaction_tags`.
- I link a `/output/*` vengono rigenerati ad ogni upload (nomi fissi `merged_clean.csv`, `report.html`), quindi più utenti concorrenti si sovrascrivono reciprocamente.
