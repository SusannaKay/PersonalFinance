# Frontend – Panoramica attuale

## Obiettivo del frontend
- Unica pagina che permette di caricare estratti conto (CSV/XLS) via modale “Azioni rapide”, far girare la pipeline di pulizia e visualizzare subito KPI, budget e drilldown.
- KPI, highlight, budget vs actual e top merchant derivano da `GET /summary/monthly`; il drilldown per categoria usa gli endpoint dedicati per merchant/transazioni e un grafico di trend mensile.
- Le azioni principali sul dato sono la riassegnazione di categoria (singola o bulk) e la cancellazione di transazioni; tagging e suggerimenti AI non sono più esposti dalla UI.
- Gli insight comportamentali e il recap AI del mese arrivano da `/behavior/insights-completi` e `/behavior/monthly/ai-overview`, con checklist spuntabile salvata lato backend.

## Stack e tecnologia
- **Framework & build**: React 19 + TypeScript con Vite (`frontend/src/main.tsx`, `vite.config.ts`). Nessun router: i tab della navbar scrollano verso le sezioni (`SECTION_ANCHORS` in `App.tsx`).
- **Librerie UI**: markup HTML/CSS custom per card, progress bar, tabella; Recharts viene usato solo dal grafico `CategoryTrendChart` (bar chart mensile).
- **Stato e data fetching**: tutta la orchestrazione vive in `App.tsx` con `useState/useEffect/useMemo/useCallback`. `InsightDashboard` e `useMonthlyAIOverview` gestiscono loading/error per gli endpoint AI.
- **Persistenza lato client**: i budget categoria impostati nella pagina Settings sono salvati in `localStorage` (`CATEGORY_BUDGETS_STORAGE_KEY`); il resto dello stato è in memoria. Le checklist AI sono persistite via API dedicate.
- **Configurazione**: `API_BASE_URL` è hardcoded a `http://localhost:8001` in `App.tsx` e passato ai componenti figlio; non ci sono variabili ambiente Vite.

## Navigazione e layout
- **Navbar**: tab statici `Dashboard`, `Budget`, `Transactions`, `Insight`, `Settings`. Non esiste routing client-side, solo scroll verso gli anchor.
- **Header dashboard**: selector anno/mese e pulsante “Carica riepilogo” (`DashboardHeader`) che richiama `GET /summary/monthly`. Al mount la chiamata parte automaticamente.
- **Highlight row**: quattro card con periodo, rapporto entrate/uscite, savings rate e importo “unknown”.
- **Hero + overview**: `HeroMonthlySummaryCard` mostra netto, budget consumato e KPI; `CategoriesOverview` evidenzia le tre spese principali con stato budget; `TopMerchantsCard` lista i merchant del mese.
- **Budget** (`#section-budget`): due tabelle (Entrate/Spese). Clic su una riga seleziona la categoria, azzera gli errori e chiama `category-merchants` + `category-transactions`.
- **Breakdown**: `CategoryBreakdownsRow` costruisce tre card donut (Income/Expenses/Savings) basate sui dati di riepilogo e sui budget correnti.
- **Trend & Transactions**: il pannello inferiore mostra una lista di trend per il tipo scelto (income/expense) e un feed transazioni semplice con delete. Il dettaglio categoria affianca tabella merchant (con riassegnazione e toggle “merchant raw”), tabella transazioni selezionabili con bulk update di categoria e un grafico mensile (`CategoryTrendChart`) per la categoria attiva. Pulsante “Vedi transazioni” carica tutte le transazioni del mese senza filtrare per categoria.
- **Insight** (`#section-insight-dashboard`): card `InsightDashboard` che combina KPI comportamentali, delta vs media 3 mesi, insight/pattern/micro-azioni e un recap con checklist spuntabile. Include pulsante “Carica file” che apre il modale di upload.
- **Settings**: pagina `CategoriesSettingsPage` per creare/rinominare/eliminare categorie e impostare budget per categoria (persistiti in `localStorage`).
- **Upload & qualità dati**: l’upload è dentro un modale `QuickActionsPanel`; al termine mostra un alert di successo, e la card “Data quality” in fondo alla pagina espone sample before/after, breakdown per categoria e link a report/CSV (`/output/*`).

## Componenti chiave
- **`App` (`frontend/src/App.tsx`)**: coordina nav, upload modale, caricamento summary, calcoli derived (highlight, breakdown, savings), gestione categorie, drilldown merchant/transazioni, bulk update e card qualità dati.
- **Dashboard widgets**: `DashboardHeader`, `HeroMonthlySummaryCard`, `CategoriesOverview`, `TopMerchantsCard`, `CategoryBreakdownsRow`, `InsightsPanel` (wrapper che ospita `InsightDashboard`) e `BottomPanel` per trend + drilldown.
- **Insight**: `InsightDashboard` usa `fetchBehaviorInsightsExtended` per KPI/trend e `useMonthlyAIOverview` per recap + checklist (`GET/PATCH /behavior/monthly/ai-overview`).
- **Settings**: `CategoriesSettingsPage` chiama le API CRUD categorie e aggiorna i budget locali con salvataggio immediato in `localStorage`.
- **Utility**: `CategoryTrendChart` (bar chart Recharts per andamento annuale di una categoria), `InfoIcon` per tooltip inline, helper API in `frontend/src/api.ts`.

## Interazione con il backend
- Upload e qualità dati: `POST /clean` + risorse statiche `/output/*`.
- Riepilogo e budget: `GET /summary/monthly`, `GET /summary/monthly/category-merchants`, `GET /summary/monthly/category-transactions`.
- Categoria & transazioni: `GET/POST/PUT/DELETE /categories`, `POST /merchants/reassign`, `POST /transactions/bulk-category`, `DELETE /transactions/{id}`, `GET /categories/{id}/monthly-trend`.
- Insight: `GET /behavior/insights-completi`, `GET /behavior/monthly/ai-overview` e `PATCH /behavior/monthly/ai-overview/checklist`.
- Tagging: API ancora presenti (`/transactions/{id}/tags`, `/transactions/{id}/tag-suggestions`, `/tags`) ma non usate dall’attuale UI.

## Stile, CSS e design system
- Gli stili vivono principalmente in `frontend/src/App.css`: layout a due colonne con card arrotondate, gradient blu/viola, pill, progress bar e tabelle scrollabili; palette categoria definita in `CATEGORY_COLORS` in `App.tsx`.
- `CategoryTrendChart` adotta il tema default di Recharts; il resto è CSS custom senza design system formale. L’uso di classi è pragmatico (`.card`, `.trend-list`, `.transactions-card`, `.settings-card`).
- `index.css` contiene ancora il boilerplate Vite ma l’impostazione visiva è data dalle classi in `App.css`.

## Limitazioni e note attuali
- URL API hardcoded; serve modifica manuale per ambienti diversi.
- Nessun router e poca separazione: `App.tsx` rimane voluminoso e accorpa sia logica business sia UI.
- Tagging e suggerimenti AI sono disponibili lato API ma nascosti dalla UI attuale.
- I budget categorie sono salvati solo nel browser; l’API `/categories` non restituisce il tipo/metriche delle categorie, quindi la tabella Settings mostra “—” in quelle colonne.
- Upload solo da modale, senza drag&drop reale né indicatore di progresso; la UI è bloccata durante `/clean`.
- Le chiamate `fetch` non hanno abort/retry e gestiscono gli errori con messaggi generici.
