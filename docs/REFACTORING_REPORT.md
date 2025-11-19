# Refactoring – Analisi iniziale

## Codice duplicato
- **Normalizzazione importi backend** – `src/api.py` (`_coerce_amount`), `src/report.py` (`_coerce_amounts`), `src/category_assigner.py` (`_coerce_amount`) e `db.py` (`_coerce_amount_value`) implementano la stessa logica per convertire stringhe con virgole/punti in `float`. Questo porta a divergenze e a bug difficili da diagnosticare. Propongo di estrarre un helper unico (es. `amount_utils.normalize_amount_value/series`) riutilizzato da API, report e assegnatore categorie.
- **Costanti e formatter frontend** – I file `frontend/src/App.tsx`, `frontend/src/components/BehaviorInsightsPanel.tsx` e `frontend/src/components/InsightDashboard.tsx` dichiarano tutti liste mese (`monthOptions`, `MONTH_LABELS`) e funzioni `formatCurrency`. Meglio spostarle in `frontend/src/utils/formatting.ts` e importarle, così manteniamo coerenti i formati e riduciamo il rischio di divergenze future.

## Codice non usato
- **`db._row_signature`** (`db.py`:205) non viene richiamata in nessun punto del progetto. È residuo di una vecchia deduplication e può essere rimossa senza impatto.
- **`merchant_cleaner.debug_top_merchants`** (`src/merchant_cleaner.py`:224) è una utility manuale non invocata. Se non è più usata in debug la si può eliminare o almeno spostare in script/docs per evitare di mantenerla nei moduli core.

## Funzioni complesse
- **`src/api.clean_statements`** supera 180 righe e mescola upload, normalizzazione, enrichment, export e persistenza. Potrebbe essere spezzata in helper (upload temp files, arricchimento DF, export, risposta) per facilitarne il test.
- **`src/api.get_monthly_summary`** ripete query/filter per categorie, tag e merchant con logica simile (parsing date/pandas). Consolidare in helper o query SQL dedicate ridurrebbe errori.
- **`db.save_transactions_from_df`** è molto annidato (validazioni, dedup, override). Separare la validazione riga e la gestione override renderebbe più leggibile e testabile.
- **`frontend/src/App.tsx`** è un componente monolitico >1700 righe che contiene stato, fetch, logica di visualizzazione e componenti UI. Conviene estrarre sezioni (budget tables, donut chart, tag manager) in componenti dedicati con hook riutilizzabili.

## Migliorie possibili
- Introdurre `amount_utils` condiviso per importi, richiamato da API/report/db/categoria: riduce bug di parsing e semplifica i test.
- Creare `frontend/src/utils/formatting.ts` con `MONTH_LABELS`, `formatCurrency`, `formatPercentage`, riutilizzate dai componenti per ottenere UI coerente.
- Estrarre hook/helper per chiamate API (es. `useMonthlySummary`, `useCategoryDetails`) in `App.tsx`, diminuendo il numero di `useCallback` duplicati.
- Valutare la rimozione o lo spostamento delle utility di debug backend (`debug_top_merchants`) in script separati per mantenere il core più snello.

## Modifiche applicate
- Creato `src/amount_utils.py` con `normalize_amount_value/series` e aggiornati `src/api.py`, `src/report.py`, `src/category_assigner.py` e `db.py` per riusare la stessa logica di parsing importi (rimuovendo i duplicati locali).
- Ripulito il backend eliminando `_row_signature` (mai usato) e `debug_top_merchants`, così i moduli core contengono solo codice effettivamente richiamato.
- Introdotto `frontend/src/utils/formatting.ts` con formatter condivisi; `App.tsx`, `components/BehaviorInsightsPanel.tsx` e `components/InsightDashboard.tsx` ora importano le stesse costanti/funzioni invece di copiarle.

## Impatto sul progetto
- Centralizzando la normalizzazione degli importi riduciamo lo scarto fra API/report/db e abbassiamo il rischio di divergenze quando arriveranno nuovi formati dagli estratti conto.
- Le funzioni e costanti UI condivise mantengono coerenti le label dei mesi e la formattazione monetaria in tutto il frontend, facilitando future correzioni locali.
- La rimozione del codice morto snellisce i file e rende più semplice capire quali helper sono veramente supportati/manutenuti.

## Punti da tenere d’occhio
- `src/api.clean_statements` e `frontend/src/App.tsx` restano molto lunghi: conviene pianificare una suddivisione in helper/hook e componenti dedicati.
- Il nuovo `amount_utils` è condiviso da molti moduli: se verranno cambiate le convenzioni (es. supporto a nuove valute) bisogna aggiornare qui e verificare gli impatti sui test di integrazione.
- La dashboard React continua a gestire fetch e presentazione nel medesimo file; estrarre API hooks (`useSummary`, `useCategoryDetails`, `useTags`) aiuterebbe a testare e riusare la logica.
