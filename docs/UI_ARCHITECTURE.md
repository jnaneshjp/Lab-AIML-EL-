# Web app architecture (one page)

One Python program serves everything: the pages, the API and the models. There is no cloud and no Node.js at demo time.

```mermaid
flowchart LR
    subgraph Browser
      OPEN[Opening page] --> SCREENS[11 working screens]
      TOUR[Guided demo] -->|moves between| SCREENS
      TOUR <-->|BroadcastChannel| NOTES[Notes window]
    end
    SCREENS <-->|JSON, pictures, live events| API[FastAPI<br/>api/app.py]
    API --> ENGINE[api/engine.py<br/>runs one inspection at a time]
    ENGINE --> PIPE[inspect/pipeline.py<br/>the seven AI steps, unchanged]
    API --> EVID[api/evidence.py] --> RES[(results/*.json<br/>reports/)]
    API --> STORE[store/db.py] --> DB[(SQLite)]
    API --> SIM[sim/line.py]
    CLI[demo start] -->|checks, then starts| API
```

**How one inspection reaches the screen.** The browser sends a photo or the name of a sample. The server runs the pipeline and
sends one event when each step ends, with the picture and the time of that step. The screen lights up the step. At the end
comes the full result, the same `InspectionResult` that the command line and the notebooks use.

## Where things are

| Part | File | What it does |
|---|---|---|
| Colours, spacing, themes | `web/src/index.css` | All tokens. Light, dark, projector and tour styles start here. |
| Frame and menu | `components/AppShell.tsx`, `TopNav.tsx`, `nav.ts` | The bar at the top, and the list of screens |
| Opening page | `screens/Opening.tsx`, `components/opening/` | The ring film and the story |
| Inspect | `screens/Inspect.tsx`, `components/inspect/` | Live pipeline, result, comparison with the design |
| Words for each AI step | `concepts.ts` | What it is, why we chose it, what to say |
| Review, Batch, History, Analytics, Designs, Simulator, Settings, Dashboard | `screens/` | One file per screen |
| Research | `screens/Research.tsx`, `components/research/` | One tab per rubric point, all numbers from files |
| Guided demo | `tour.ts` (the text), `lib/tour.tsx` (keys, clock), `components/TourBar.tsx`, `screens/Presenter.tsx` | Moves through the real screens |
| Talking to the server | `lib/api.ts`, `lib/stream.ts`, `lib/schema.d.ts` | The types are generated from the API |
| Start check | `src/jewelinspect/preflight.py` | Everything `demo start` tests |
| Recording | `src/jewelinspect/demo_record.py` | Films the guided demo in a real browser |

## Rules we kept

- **No number is typed into the web app.** Results come from `results/`, `reports/` or the database, or from the live run. A missing file
  shows "not yet measured".
- **Every result carries its label**: synthetic, real or simulated demo.
- **The models are not touched.** The web app calls the same pipeline as the command line.
- **The tour has no screens of its own** for the results. It presses "next" on the real ones, so it cannot show something the app does not do.
- **The safety net is honest.** If a live run of a sample fails, the app shows a real run kept by `demo start`, with a badge.
  If the alert of the production line is late, the tour shows a real run recorded on the same computer, labelled as recorded (`api/line.py`).

## Tests

`tests/test_api.py` calls the API. `tests/test_e2e.py` drives the built app in a real browser (`python -m pytest -m e2e`, needs
`pip install -r requirements-dev.txt`, then `python -m playwright install chromium`).
