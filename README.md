# Personal Finance – Bank Cleaner

Pipeline completa per normalizzare estratti conto multi-banca, ripulire i nomi dei merchant, proporre/assegnare una categoria di spesa, generare un report HTML e offrire un'API + dashboard React per esplorare i dati. Tutto gira in locale su SQLite e può sfruttare modelli LLM opzionali per aumentare la copertura.

## Funzionalità principali
- **Ingestion intelligente**: importa CSV/Excel/HTML, memorizza i mapping delle colonne e gestisce anche l'export PayPal (`src/ingestion.py`).
- **Pulizia merchant**: rimuove prefissi, token casuali e caratteri rumorosi, calcola metriche di leggibilità e usa cache AI opzionale (`src/merchant_cleaner.py`, `src/ai_merchant_mapper.py`).
- **Assegnazione categorie**: combina regole salvate su DB, storico transazioni, dizionari di keyword e una knowledge base locale (`config/merchant_category_hints.json`) senza più dipendere da modelli AI (`src/category_assigner.py`).
- **Reporting**: esporta CSV normalizzati e un report HTML con breakdown per categoria e KPI di leggibilità (`src/report.py` + `output/`).
- **API FastAPI**: endpoint per caricamento file, riepiloghi mensili, gestione tag, override categorie e download dei dati (`src/api.py`, `run_api.py`).
- **Dashboard React/Vite**: UI single-page per monitorare budget, categorie, trend e transazioni (`frontend/`).

## Architettura in breve
1. **CLI / API** caricano uno o più file dalla cartella `data/` (o upload via HTTP).
2. Il modulo di ingestion normalizza lo schema logico e salva gli output in `output/`.
3. Merchant cleaner + category assigner arricchiscono il DataFrame.
4. I dati persistono in SQLite (`bank_cleaner.db`) insieme a tag e override.
5. L'API espone riepiloghi; il frontend legge l'API locale.

## Prerequisiti
- Python 3.11+
- Node.js 20+ + npm (per il frontend)
- [uvicorn](https://www.uvicorn.org/) installato tramite `requirements.txt`
- Facoltativo: chiave OpenAI compatibile per i suggerimenti AI

## Setup backend
```bash
python -m venv .venv
source .venv/bin/activate   # su Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Esempi di directory locali (non versionate):
- `data/` → CSV/XLS originali
- `output/` → CSV puliti + `report.html`
- `bank_cleaner.db` → database SQLite
- `config/mappings.json` → mapping colonne per banca
- `config/merchant_ai_mappings.json` → cache per suggerimenti AI
- `config/merchant_category_hints.json` → knowledge base locale di indizi merchant → categoria

### Knowledge base locale per le categorie
Per replicare il flusso “cerco indizi → decido una categoria” puoi mantenere un dizionario personalizzato in `config/merchant_category_hints.json`. Ogni chiave è una stringa (anche parziale) da cercare nel merchant ripulito, nel `merchant_raw` o nella descrizione; il valore è il relativo `category_id` (puoi usare sia gli ID inglesi sia le label italiane). Durante la pipeline `assign_category_smart` consulta prima questo file e assegna immediatamente la categoria se trova un match, senza necessità di modelli AI. Aggiornare il file significa quindi trasferire nel software gli appunti che raccogli online quando indaghi un merchant sconosciuto.

## Variabili d'ambiente utili
| Nome | Descrizione |
| --- | --- |
| `AI_ENABLED` | `"1"/"true"` per attivare i suggerimenti AI sui merchant |
| `OPENAI_KEY` | API key usata da tutti i moduli AI |
| `OPENAI_MODEL` | Modello chat completions di default (es. `gpt-4o-mini`) |
| `OPENAI_ENDPOINT` | Endpoint compatibile OpenAI per le chiamate HTTP dirette (`ai_merchant_mapper`) |
| `OPENAI_TAG_MODEL` | (Opzionale) override del modello per il suggerimento tag |
| `PERSONAL_FINANCE_HOST` | Host API locale; default sicuro `127.0.0.1` |
| `PERSONAL_FINANCE_PORT` | Porta API locale; default `8001` |
| `PERSONAL_FINANCE_DB_PATH` | Path SQLite esplicito; default `bank_cleaner.db` nella root progetto |
| `VITE_API_BASE_URL` | Base URL usata dal frontend Vite; default `http://127.0.0.1:8001` |
Le variabili possono essere definite in `.env` (già ignorato da git).

## Utilizzo CLI
```bash
# Attiva la virtualenv e poi:
python -m src.main data/estratto1.csv data/estratto2.xlsx
```
Output prodotti:
- `output/output_merged_raw.csv` → dati normalizzati
- `output/YYYYMMDD_HHMMSS_merged_clean.csv` → dati puliti + categorie, versionati
- `output/YYYYMMDD_HHMMSS_report.html` → report HTML versionato
- DB aggiornato con le nuove transazioni + log AI

## API FastAPI
### Avvio
```bash
source .venv/bin/activate
python run_api.py      # esegue uvicorn su http://127.0.0.1:8001 con reload
```

Per sicurezza l'API parte su localhost. Se la esponi in LAN/Tailscale con
`PERSONAL_FINANCE_HOST=0.0.0.0`, mettila dietro autenticazione: le rotte gestiscono
dati finanziari personali e permettono anche modifiche/cancellazioni.

### Rotte principali
- `POST /clean` → upload multiplo di file, restituisce KPI, CSV/report e sincronizza il DB.
- `GET /summary/monthly` → riepilogo mese con entrate/uscite, top merchant e breakdown per categoria/tag.
- `GET /summary/monthly/category-merchants` → merchant principali per categoria filtrata.
- `GET /categories` / `GET /tags` → meta-dati per la UI.
- `GET /analysis/monthly` → analisi locale del mese: confronti, ricorrenti, piccole spese, previsione, dati per il simulatore.
- `POST /transactions/{id}/tags`, `DELETE /transactions/{id}/tags` → gestione tag.
- `POST /merchants/reassign` → override di categoria persistente.
- `DELETE /transactions/{id}` → elimina una transazione (soft-delete nel DB).

Consulta `src/api.py` per l'elenco completo e i modelli Pydantic.

## Pagina Analisi
Sostituisce il vecchio Money Coach: tutto è calcolato in locale da `src/spending_analysis.py`, senza AI e senza rete.

- **Confronto**: ogni categoria rispetto alla media di fino a 3 mesi precedenti con dati. Se il mese è ancora aperto si confrontano solo gli stessi giorni.
- **Ricorrenti**: addebiti a distanza regolare e importo simile, più le regole confermate in Pianificazione; costo annuo, aumenti di prezzo, addebiti ancora attesi.
- **Piccole spese**: acquisti non ricorrenti fino a 10 €, con stima annua.
- **Previsione di fine mese**: già speso + ricorrenti in arrivo + quanto si spende di solito nei giorni che restano.
- **Simulatore**: quanto resterebbe riducendo una categoria o togliendo una ricorrenza.

Non contano come spese i giroconti tra conti propri e la categoria "Investimenti & Risparmio"; non contano come entrate giroconti e rimborsi. La pagina elenca cosa ha escluso.

## App per Mac
```bash
bash mac_app/build_app.sh
```
Compila l'interfaccia, assembla `Personal Finance.app` con un proprio Python e la mette in Applicazioni. Serve un Mac Apple Silicon con npm e gli strumenti di sviluppo Apple.

- I dati dell'app stanno in `~/Library/Application Support/PersonalFinance`. Alla prima installazione viene copiato `bank_cleaner.db` da questa cartella; dopo, i due database sono indipendenti.
- Rilanciare lo script aggiorna l'app e non tocca i dati.
- Il server interno ascolta solo su `127.0.0.1`, su una porta scelta a ogni avvio, e si spegne chiudendo la finestra.
- In caso di problemi: `~/Library/Application Support/PersonalFinance/app.log`.

## Frontend React (dashboard)
```bash
cd frontend
npm install
npm run dev     # http://127.0.0.1:5173
```
Per collegarsi all'API locale lasciare `VITE_API_BASE_URL = http://127.0.0.1:8001` (default in `frontend/src/App.tsx`). In produzione configura reverse proxy o variabile d'ambiente nel bundler.

## Workflow suggerito
1. Copia gli estratti conto CSV/XLS in `data/`.
2. Lancia il CLI per una pulizia veloce oppure carica i file dalla dashboard (tab Transactions → Upload).
3. Verifica `output/report.html` e controlla il tasso di leggibilità (goal ≥ 90%).
4. Usa la dashboard/API per correggere categorie, aggiungere tag e consultare budget/storico.
5. Ripeti: nuovi caricamenti aggiornano automaticamente DB e grafici.

## Test e qualità
```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
cd frontend && npm run lint && npm run build
```

- `tests/test_readability_threshold.py` → script manuale che assicura ≥ 90% di merchant leggibili basandosi sui CSV in `data/`.
- `tests/test_transaction_type.py` → protegge la distinzione expense / income / refund / transfer.
- `tests/test_analytics_transaction_type.py` → evita che giroconti/rimborsi gonfino le entrate.

## Struttura cartelle (principali)
```
├── src/                    # Moduli core Python (ingestion, AI helper, API, report)
├── frontend/               # Dashboard React + Vite
├── mac_app/                # App per Mac: finestra, lanciatore, script di assemblaggio
├── config/                 # Mapping colonne + cache AI
├── data/                   # File d’ingresso (non versionati)
├── output/                 # Artefatti generati (non versionati)
├── tests/                  # Script manuali/di supporto
├── bank_cleaner.db         # SQLite
└── run_api.py              # Entrypoint FastAPI
```

## Note su dati sensibili
Questa repo è pensata per dati personali: tieni `data/`, `output/`, `.env` e `bank_cleaner.db` fuori da git (già gestito in `.gitignore`). Prima di pubblicare screenshot o CSV puliti, maschera importi e merchant sensibili.
