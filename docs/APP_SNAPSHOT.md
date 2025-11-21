# Web App – Snapshot versione attuale

## Descrizione sintetica
- Dashboard locale per normalizzare estratti conto multi-banca, arricchirli con categorie/tag e visualizzare budget e trend.
- Utente principale: persona che gestisce le proprie finanze (scenario “Amy”), con dati salvati in SQLite sul proprio computer.
- Output concreto: CSV pulito (`output/merged_clean.csv`), report HTML condivisibile, dashboard React con KPI/tabelle e insight comportamentali alimentati da AI.
- L’app offre sia una CLI (`src/main.py`) sia un’interfaccia web (frontend React) che parlano alla stessa API FastAPI.
- L’ecosistema include moduli AI opzionali (merchant cleaner, assegnazione categorie, tag, behavior insights) che lavorano solo se configurati.

## Funzionalità principali
- **Ingestion & normalizzazione** (`src/ingestion.py`, `src/ingestion_paypal.py`, `/clean`): input da CSV/XLS/PayPal; output DataFrame normalizzato con colonne logiche (`date`, `merchant_raw`, `amount`, ecc.) pronto per cleaning/reporting.
- **Pulizia merchant** (`src/merchant_cleaner.py`, `ai_merchant_mapper.py`): prende `merchant_raw`, rimuove prefissi/rumore, applica pattern e, se necessario, interpella l’AI per suggerire un nome leggibile; output `merchant_clean` e punteggio di leggibilità.
- **Assegnazione categorie** (`src/category_assigner.py`): usa override, storico, keyword e una knowledge base locale (`config/merchant_category_hints.json`); in ultimo prova un matching fuzzy con merchant simili; output `category_id` + label per ogni transazione senza ricorrere ad AI.
- **Persistenza e tag** (`db.py` + API): salva transazioni pulite su SQLite, permette override dei merchant (`/merchants/reassign`), cancellazione transazioni (`DELETE /transactions/{id}`), creazione tag, associazione e rimozione (`/transactions/{id}/tags`).
- **Dashboard React** (`frontend/src/App.tsx`): mostra riepilogo mensile (`/summary/monthly`), budget vs actual, trend, feed transazioni con tagging, card data quality e modulo upload; restituisce all’utente insight immediati e link a CSV/report.
- **Insight AI** (`/behavior/monthly/insights`, `/behavior/insights-completi`, `/transactions/{id}/tag-suggestions`): produce summary narrativi, pattern e suggerimenti d’azione, oltre a suggerire tag contestuali per singole transazioni.

## Flusso utente
1. L’utente apre la dashboard (`npm run dev`) e seleziona anno/mese dalla welcome card; la UI chiama `GET /summary/monthly` e popola KPI e grafici.
2. Se mancano dati, l’utente carica file CSV/XLS nella sezione “Carica estratti e pulizia”; il frontend invia `POST /clean`, che esegue ingestion → merchant cleaning → categorizzazione → salvataggio DB.
3. Al termine riceve metriche di qualità (numero transazioni, readability) e link a `report.html` e al CSV pulito grazie allo static server `/output`.
4. Usando tabelle Budget/Trends sceglie una categoria → la UI richiama `/summary/monthly/category-merchants` e `/summary/monthly/category-transactions` per mostrare merchant rilevanti e transazioni dettagliate.
5. Dal drilldown può cambiare categoria a un merchant (`POST /merchants/reassign`), eliminare transazioni errate (`DELETE /transactions/{id}`) o applicare tag personalizzati (`POST/DELETE /transactions/{id}/tags`), con refresh automatico delle liste.
6. Nel feed transazioni può chiedere suggerimenti AI (`GET /transactions/{tx}/tag-suggestions`) e applicare i tag proposti con un click.
7. Le sezioni Behavior e Insight Dashboard permettono di generare insight narrativi e analisi a 3 mesi chiamando gli endpoint AI forniti.
8. Il ciclo può essere ripetuto con nuovi file: i dati vengono deduplicati sul DB, quindi le viste si aggiornano automaticamente.

## Architettura ad alto livello
- **Frontend**: SPA React/Vite (TypeScript) con componenti `App`, `BehaviorInsightsPanel` e `InsightDashboard`. Comunica esclusivamente via HTTP `fetch` verso l’API locale, conserva stato in RAM e note in `localStorage`.
- **Backend**: FastAPI (`src/api.py`) che orchestra ingestion, cleaning, categorizzazione, reporting, analytics e gestione tag/merchant. Tutta la logica è in moduli `src/*.py`; `run_api.py` lancia Uvicorn.
- **Database**: SQLite (`bank_cleaner.db`) con tabelle `transactions`, `categories`, `tags`, `transaction_tags`, `merchant_category_overrides`. Gli helper in `db.py` centralizzano inserimenti, deduplica e override.
- **Servizi esterni**: opzionale OpenAI (chat completions) per pulire merchant (`ai_merchant_mapper`), generare insight comportamentali (`ai_behavior_insights`/`ai_monthly_*`) e suggerire tag (`ai_tag_suggester`). Richiede `OPENAI_KEY` e modelli configurati.
- **Artefatti**: CSV normalizzati e `report.html` salvati su disco (`output/`) e serviti via `/output/*`.

## Dati gestiti
- **Transazioni**: campi principali `date`, `merchant_raw`, `merchant_clean`, `amount`, `currency`, `account`, `category_id`, `source_file`, `tags[]`. Le colonne pulite rispettano `LOGICAL_COLUMNS` di `src/schema_logical.py`.
- **Categorie**: mappa `CATEGORIES` in `db.py` (id string + label italiano) più override utente salvati in `merchant_category_overrides`.
- **Tag**: tabella `tags` con flag `archived`, join `transaction_tags` per le associazioni; i conteggi vengono calcolati per `GET /tags`.
- **Output file**: `output/output_merged_raw.csv`, `output/merged_clean.csv`, `output/report.html`.
- **Insights**: strutture JSON con metriche (`total_income`, `by_category`, bucket essenziali/discrezionali/crescita, zero-spend days) e testi AI (summary, pattern, suggestions) salvate solo in memoria/response.

## Metriche o risultati chiave
- **Readability**: `CleanResponse` fornisce `readable_merchants` e `readable_ratio` (target ≥ 90%) calcolati da `merchant_cleaner.is_readable`.
- **Budget/KPI**: `MonthlySummary` ritorna `total_income`, `total_expenses`, `net`, breakdown per categoria e tag, top merchant, usati per highlights, donut, trend e progress bar.
- **Behavior analytics** (`analytics.py`): calcola bucket Essenziali/Discrezionali/Crescita, giorni con spesa, zero-spend days, weekend vs weekday, max spend day, trend a 3 mesi e delta rispetto alla media.
- **Tag usage**: `GET /tags` restituisce `usage_count` per tag, mentre `summaryData.by_tag` quantifica l’impatto monetario nel mese selezionato.
- **Override count**: `POST /merchants/reassign` restituisce `updated_transactions` per capire l’effetto dell’override.

## Limitazioni attuali
- Deployment pensato solo per uso locale: niente autenticazione, rate limiting o multi-tenant; il DB SQLite e gli artefatti su disco non sono sicuri in ambienti condivisi.
- `/clean` è sincrono e CPU-bound; file voluminosi bloccano l’intero worker e la UI mostra solo uno stato “Elaborazione…” senza progresso.
- I nomi dei file generati sono statici (`merged_clean.csv`, `report.html`), quindi ogni run sovrascrive la precedente senza versioning.
- Budget, palette colore, net worth base, copy testuale e nav sono hardcoded nel frontend; non esistono impostazioni lato backend per personalizzarli.
- Il componente `App` accentra molta logica: assenza di separazione rende complesso riusare sezioni o introdurre routing client-side.
- Gli endpoint AI dipendono da OpenAI: senza chiavi valide restituiscono solo messaggi fallback, ma l’utente non riceve dettagli sul motivo; inoltre non esistono quote o gestione errori raffinata.
- La cancellazione di transazioni è definitiva (`DELETE` diretto) e non c’è possibilità di “undo” o archivio; anche i tag vengono rimossi senza conferma.
- La deduplica delle transazioni si basa su signature `date+amount+merchant+account`; non sono gestiti hash file o import idempotenti per casi limite (es. account multipli con stessi parametri).

## Idee future / backlog (solo TODO esistenti)
- Non sono presenti TODO o commenti di backlog nel codice attuale; eventuali idee future dovranno essere aggiunte esplicitamente in seguito.
