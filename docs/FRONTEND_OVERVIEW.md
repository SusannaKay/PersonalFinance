# Frontend – Panoramica attuale

## Obiettivo del frontend
- Permette di caricare estratti conto multipli (CSV/XLS) e lanciare la pipeline di pulizia direttamente dalla UI (`section-settings` in `frontend/src/App.tsx`).
- Mostra riepiloghi mensili, budget vs actual, KPI e grafici a donut derivati dall'endpoint `/summary/monthly` e dai dati normalizzati salvati sul DB locale.
- Consente di fare drill-down per categoria, vedere i merchant principali, riassegnare categorie e cancellare transazioni singole senza lasciare la pagina.
- Gestisce i tag (aggiunta, rimozione, suggerimenti AI) per aiutare l'utente a contestualizzare le spese e mantiene una libreria aggiornata con le statistiche d'uso.
- Offre due pannelli dedicati agli insight comportamentali (uno sintetico e uno dettagliato) alimentati dagli endpoint AI del backend.

## Stack e tecnologia
- **Framework & build**: React 19 con TypeScript, bundle tramite Vite (`frontend/src/main.tsx`, `vite.config.ts`). Non c'è un router: l'app è una single page che usa ancore e scroll nella stessa view.
- **Librerie UI**: nessuna libreria esterna; tutti i widget (donut, progress bar, cards, tables) sono costruiti con markup HTML e CSS custom. I grafici a donut sfruttano `conic-gradient`.
- **Stato e data fetching**: `App` usa `useState`, `useEffect`, `useMemo` e `useCallback` per orchestrare lo stato locale (file selezionati, riepiloghi mensili, categorie, transazioni, tag, errori). `BehaviorInsightsPanel` e `InsightDashboard` hanno stato interno per anno/mese, errori e loading.
- **API helpers**: `frontend/src/api.ts` espone funzioni typed per `fetchBehaviorInsights`, `fetchBehaviorInsightsExtended` e `fetchTagSuggestions`, tutte basate su `fetch`.
- **Persistenza lato client**: solo `InsightDashboard` salva note locali in `localStorage` (chiavi `insight-rules-<year>-<month>`). Il resto dello stato vive nella sessione corrente in memoria.
- **Configurazione**: l'URL dell'API (`API_BASE_URL = http://localhost:8000`) è hardcoded in `App.tsx` e passato come prop ai componenti figlio; non sono usate variabili ambiente Vite.

## Struttura pagine e layout
- **Shell e navigazione** (`/`): la navbar di `App` definisce tab statici (Dashboard, Trends, Accounts, Budget, Actuals, Transactions, Insight, Insight Dashboard, Settings) che scrollano verso le sezioni corrispondenti (`SECTION_ANCHORS`).
- **`section-dashboard`**: hero card con messaggio di benvenuto, selettori di anno e mese e bottone che invoca `handleSummaryLoad` → `GET /summary/monthly`.
- **`section-summary`**: pannello riepilogo con card KPI e tre mini-tabelle (categorie in entrata/uscita e top merchant) generate dal payload `MonthlySummary`.
- **`section-budget`**: due tabelle “Entrate” e “Spese” costruite da `incomeBudgetRows` e `expenseBudgetRows`; cliccando una riga viene impostata `selectedCategory` e vengono chiamati `/summary/monthly/category-merchants` e `/summary/monthly/category-transactions`.
- **`section-actuals`**: tre card donut (income, expenses, savings) basate sui dati del riepilogo corrente; non fanno chiamate API aggiuntive.
- **`section-behavior-insights`**: rende `BehaviorInsightsPanel`, che raccoglie anno/mese, chiama `GET /behavior/monthly/insights` e mostra metriche + insight LLM.
- **`section-insight-dashboard`**: monta `InsightDashboard`, che invoca `GET /behavior/insights-completi`, mostra trend a 3 mesi e permette di salvare “regole” locali per il mese.
- **`section-tags`**: “Tag insights” usa `summaryData.by_tag` e la libreria tag caricata da `GET /tags` per mostrare i top tag e la lista completa con contatori.
- **`section-trends` & `accounts`**: contiene due card principali: “Trends” (progress bar sulle categorie selezionate) e “Transactions” (feed interattivo). Quest'ultimo usa i dati caricati per la categoria selezionata, abilita toggle per mostrare il merchant raw, e consente di aggiungere/rimuovere tag (`POST/DELETE /transactions/{id}/tags`), chiedere suggerimenti AI (`GET /transactions/{id}/tag-suggestions`) e cancellare transazioni (`DELETE /transactions/{id}`).
- **`section-settings`**: modulo di upload per i CSV che invia `FormData` a `POST /clean`, mostra la lista file selezionati e messaggi di stato/errore.
- **`section-transactions`** (drilldown tabellare): due tabelle affiancate. La prima elenca merchant e statistiche (derivanti da `/summary/.../category-merchants`) con menù a tendina per riassegnare categoria (`POST /merchants/reassign`). La seconda mostra tutte le transazioni della categoria selezionata (dati di `/summary/.../category-transactions`) con pulsante di delete.
- **Card “Data quality”**: visibile dopo una pulizia, mostra il campione “before/after” e il breakdown di categoria ritornati da `POST /clean`, con link ai file statici serviti da `/output/<file>`.

## Componenti chiave
- **`App` (`frontend/src/App.tsx`)**: componente monolitico che gestisce nav, upload, riepilogo mensile, budget tables, trend, transaction feed, tagging, drilldown e card di qualità dati. Riceve direttamente le risposte degli endpoint REST e calcola tutte le derived metrics.
- **`BehaviorInsightsPanel` (`frontend/src/components/BehaviorInsightsPanel.tsx`)**: card autonoma che prende `apiBaseUrl` come prop, raccoglie anno/mese dal form, chiama `fetchBehaviorInsights` e visualizza metriche aggregate più tre blocchi di insight (summary, pattern, azioni).
- **`InsightDashboard` (`frontend/src/components/InsightDashboard.tsx`)**: dashboard più estesa per insight storici; richiama `fetchBehaviorInsightsExtended`, mostra KPI (spesa, bucket, abitudini, weekend vs weekday), tabella trend 3 mesi, delta vs media e sezione di note locali persistite in `localStorage`.
- **`InfoIcon` (definito in `App.tsx`)**: micro-componente riusato in tutta la UI per mostrare tooltip contestuali; gestisce il proprio stato `open` e un timeout su `onBlur`.
- **API helpers (`frontend/src/api.ts`)**: non è un componente ma costituisce il punto unico per le chiamate ai due endpoint behavior e a quello di tag suggestion, mantenendo typed responses riutilizzate da `App` e dai pannelli insight.

## Stile, CSS e design system
- Gli stili principali sono definiti in `frontend/src/App.css`: gradient di background, pattern di card arrotondate, griglie responsive (`grid-template-columns` con `auto-fit`), tipografia `Inter` e colori saturi (blu/viola per la shell, palette `CATEGORY_COLORS` per categorie, verdi/rossi per KPI).
- `frontend/src/index.css` contiene ancora il boilerplate Vite ma di fatto viene sovrascritto dalla shell principale.
- Naming CSS pragmatico (`.card`, `.summary-panel`, `.donut`, `.tag-chip`, `.trend-row`), senza BEM formale ma coerente. Componenti dinamici (donut chart, progress bar) usano gradient ed elementi nested.
- Non c'è un design system modulare: pattern come card, badge, tooltip e chip sono scritti a mano e ripetuti; eventuali modifiche globali richiedono editing diretto sulle classi.
- Tooltips e badge condividono colori in linea con `CATEGORY_COLORS` e con l’enfasi su stato (verde per success, rosso per warning).

## Interazione con il backend
- `POST /clean` per caricare file e ottenere `CleanResponse`, oltre a link ai file statici (`/output/merged_clean.csv`, `/output/report.html`).
- `GET /summary/monthly` per tutte le card riepilogo, KPI, donut, highlight e trend di base.
- `GET /summary/monthly/category-merchants` e `GET /summary/monthly/category-transactions` per popolare la sezione drilldown quando l’utente seleziona una categoria.
- `GET /categories` popola i `<select>` per riassegnare merchant; `GET /tags` alimenta la libreria “Tag insights”.
- `POST /merchants/reassign` applica override persistenti; `DELETE /transactions/{id}` elimina una transazione (soft delete a livello DB).
- `POST /transactions/{id}/tags`, `DELETE /transactions/{id}/tags?tag=` e `GET /transactions/{id}/tag-suggestions` gestiscono il ciclo di vita dei tag e dei suggerimenti AI.
- `GET /behavior/monthly/insights` e `GET /behavior/insights-completi` alimentano rispettivamente il pannello sintetico e l’Insight Dashboard.

## Limitazioni e note attuali
- `API_BASE_URL` è fissato a `http://localhost:8000`; per ambienti diversi servono modifiche manuali o un refactoring con variabili Vite.
- Budgets, palette colore, net worth di base e copy (“Ben tornata, Amy!”) sono hardcoded: non esistono preferenze persistite né caricamento dinamico da backend.
- `App.tsx` è molto voluminoso e accorpa logica di upload, reporting, tagging e visualizzazione; l’assenza di componenti secondari o di uno store condiviso rende più difficile estendere la UI.
- Le API sono consumate senza abort controller o retry; errori vengono mostrati solo tramite stringhe generiche e non c’è caching client-side.
- Il feed transazioni e il drilldown caricano solo le prime N voci ma non c’è paginazione lato backend; tutte le transazioni della categoria selezionata vengono scaricate ad ogni azione.
- I CSS di base (`index.css`) non sono stati ripuliti e potrebbero introdurre side-effect se l’app crescesse con nuove viste.
- L’upload blocca la UI durante `/clean` e non mostra progressivo o dimensioni; non c’è supporto drag&drop reale o salvataggio dello stato dei file.
