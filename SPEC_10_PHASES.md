# PulseBoard Studio — 10-Phase Architecture & Feature Specification

PulseBoard Studio is an interactive Workflow & Pipeline Studio Web App built with **FastAPI**, **SQLite WAL**, and a **Vanilla ES6 / SVG / Canvas** single-page UI (zero external CDN calls, zero npm build step).

## Global Architecture & Visual Design Standards
- **Backend Entrypoint:** `app/main.py` exposing `app = FastAPI(title="PulseBoard Studio")` and serving `static/index.html` at `/` and static files at `/static/*`.
- **Database:** `app/db.py` using SQLite in `WAL` mode (`PRAGMA journal_mode=WAL;`) stored at `data/pulseboard.db` (or `PULSEBOARD_DB_PATH` env var).
- **UI Aesthetic:** High-contrast dark studio theme (`#0b1120` canvas, `#111827` cards, `#1e293b` borders, `#38bdf8` cyan / `#a855f7` purple / `#22c55e` emerald accents, `Inter`/`system-ui` typography), responsive 3-column workbench layout (Left Palette/Templates, Center Interactive SVG/Canvas DAG Stage + Toolbar, Right Inspector/Rules/Telemetry Drawer), zero overlapping labels, zero console errors, zero 4xx/5xx responses.
- **20+ Interactive Buttons Required** with exact DOM IDs documented below so automated real-user Playwright tests can click every control.

---

## Phase 1: Core FastAPI Skeleton, SQLite WAL Schema & Workspace CRUD
- **Backend (`app/db.py`, `app/main.py`, `app/models.py`):**
  - Initialize SQLite WAL tables: `pipelines(id, name, description, graph_json, created_at, updated_at)`, `pipeline_runs(id, pipeline_id, status, duration_ms, steps_json, created_at)`, `rules(id, pipeline_id, name, condition_expr, action_type, enabled, created_at)`, `telemetry_events(id, pipeline_id, level, message, metric_val, created_at)`.
  - Seed 1 default pipeline (`"Order Fulfillment DAG"`) with 4 nodes (`ingest`, `validate`, `enrich`, `dispatch`) and 3 directed edges on first boot if DB is empty.
  - Endpoints:
    - `GET /api/health` -> `{"status": "ok", "app": "PulseBoard Studio", "db_mode": "wal"}`
    - `GET /api/pipelines` -> list all pipelines
    - `POST /api/pipelines` -> create pipeline (`name`, `description`, optional `graph`)
    - `GET /api/pipelines/{pid}` -> get pipeline detail
    - `PUT /api/pipelines/{pid}` -> update pipeline name/description/graph
    - `DELETE /api/pipelines/{pid}` -> delete pipeline
- **Frontend (`static/index.html`, `static/styles.css`, `static/app.js`):**
  - Top header with brand `"PulseBoard Studio"`, live status pill `#health-badge`, pipeline selector `#pipeline-select`, `#btn-new-pipeline`, `#btn-save-pipeline`, `#btn-delete-pipeline`, and `#btn-refresh-all`.
  - New Pipeline Modal (`#modal-new-pipeline`) with `#input-pipeline-name`, `#input-pipeline-desc`, `#btn-create-pipeline-confirm`, `#btn-close-modal`.
- **Tests (`tests/test_phase1.py`):** Verify `/api/health`, WAL mode, seed pipeline, and full CRUD lifecycle.

---

## Phase 2: Interactive SVG DAG Canvas & Node Palette Builder
- **Frontend (`static/dag.js` imported or wired into `static/app.js`, `static/styles.css`):**
  - Render interactive SVG DAG canvas (`#dag-svg`) showing nodes as styled cards with type badges, input/output ports, and curved Bezier SVG edges (`path.dag-edge`).
  - Left Node Palette buttons:
    - `#btn-add-source` (Add Source Node)
    - `#btn-add-transform` (Add Transform Node)
    - `#btn-add-filter` (Add Filter Node)
    - `#btn-add-sink` (Add Sink Node)
  - Node selection updates Inspector (`#node-inspector`) showing `#input-node-label`, `#input-node-latency`, `#btn-update-node`, `#btn-remove-node`.
  - `#btn-auto-layout` arranges nodes cleanly in topological columns with generous spacing (no overlaps).
  - `#btn-connect-selected` connects the last two selected nodes (or auto-connects the newly added node to the previous tail node) and persists via `PUT /api/pipelines/{pid}`.
- **Tests (`tests/test_phase2.py`):** Verify graph update persistence with added nodes and edges.

---

## Phase 3: Topological DAG Validation, Cycle Detection & Execution Engine
- **Backend (`app/dag_engine.py`, wired into `app/main.py`):**
  - Implement Kahn's algorithm topological sort, cycle detection, disconnected-node warning, and critical-path latency calculation.
  - Endpoints:
    - `POST /api/pipelines/{pid}/validate` -> `{"valid": bool, "order": [...], "cycles": [...], "warnings": [...], "estimated_ms": int}`
    - `POST /api/pipelines/{pid}/execute` -> executes nodes in topological order, simulates step execution, writes a row to `pipeline_runs` and events to `telemetry_events`, returns run report (`run_id`, `status`, `duration_ms`, `steps`).
    - `GET /api/pipelines/{pid}/runs` -> returns run history.
- **Frontend:**
  - Toolbar buttons `#btn-validate-dag` and `#btn-run-pipeline`.
  - Validation banner `#dag-status-banner` showing `"DAG Valid"` or cycle errors.
  - Animated node execution glow + run results panel `#run-history-list`.
- **Tests (`tests/test_phase3.py`):** Test valid DAG execution, cycle rejection (400 or `valid: false`), and run history persistence.

---

## Phase 4: Undo / Redo Command History & Snapshot Checkpoints
- **Frontend (`static/history.js` or module in `static/app.js`) & Backend:**
  - Maintain client-side immutable graph history stack (`undoStack`, `redoStack`) with toolbar buttons `#btn-undo`, `#btn-redo`, and `#history-depth-badge`.
  - Clicking `#btn-undo` reverts the last node/edge mutation and syncs to server; `#btn-redo` reapplies it.
  - Add `#btn-snapshot-save` button calling `POST /api/pipelines/{pid}/snapshots` and `#btn-snapshot-restore` calling `POST /api/pipelines/{pid}/snapshots/restore` (stored in SQLite `snapshots` table).
- **Tests (`tests/test_phase4.py`):** Verify snapshot creation and restore endpoints.

---

## Phase 5: Automation Rules Engine (Condition Evaluator & Trigger Actions)
- **Backend (`app/rules.py`, wired into `app/main.py`):**
  - Safe expression evaluator (no `eval()`): supports `latency_ms > X`, `error_rate >= X`, `node_count > X`, `status == 'failed'`.
  - Endpoints:
    - `GET /api/pipelines/{pid}/rules`
    - `POST /api/pipelines/{pid}/rules` (`name`, `condition_expr`, `action_type`: `notify|retry|halt`)
    - `PATCH /api/rules/{rid}/toggle`
    - `DELETE /api/rules/{rid}`
    - `POST /api/pipelines/{pid}/rules/evaluate` -> evaluates all enabled rules against latest run metrics and logs triggered actions to `telemetry_events`.
- **Frontend:**
  - Rules tab (`#tab-rules`) with `#input-rule-name`, `#input-rule-expr`, `#select-rule-action`, `#btn-add-rule`, `#btn-eval-rules`, and per-rule toggle/delete buttons.
- **Tests (`tests/test_phase5.py`):** Verify rule creation, safe condition evaluation, toggle, and trigger telemetry emission.

---

## Phase 6: Live Telemetry Stream, Canvas Sparkline & Filterable Event Log
- **Backend (`app/telemetry.py`, wired into `app/main.py`):**
  - Endpoints:
    - `GET /api/pipelines/{pid}/telemetry?level=ALL|INFO|WARN|ERROR`
    - `POST /api/pipelines/{pid}/telemetry/emit` (inject synthetic telemetry pulse)
    - `DELETE /api/pipelines/{pid}/telemetry` (clear telemetry log)
- **Frontend:**
  - Telemetry tab (`#tab-telemetry`) with HTML5 `<canvas id="telemetry-canvas">` live latency sparkline chart.
  - Filter buttons `#btn-filter-all`, `#btn-filter-warn`, `#btn-filter-error`, `#btn-emit-pulse`, `#btn-clear-telemetry`.
- **Tests (`tests/test_phase6.py`):** Verify telemetry emission, level filtering, and clear endpoint.

---

## Phase 7: Pipeline Templates Library & One-Click Blueprint Cloning
- **Backend (`app/templates.py`, wired into `app/main.py`):**
  - Built-in templates: `"ETL Data Lakehouse"`, `"ML Inference Fan-Out"`, `"Incident Auto-Remediation"`.
  - Endpoints:
    - `GET /api/templates`
    - `POST /api/templates/{template_id}/instantiate` -> creates a new pipeline from the template and returns it.
- **Frontend:**
  - Templates section in left sidebar with `#btn-load-templates` and template clone buttons `.btn-clone-template` (including `#btn-clone-etl`).
- **Tests (`tests/test_phase7.py`):** Verify listing templates and instantiating a valid runnable pipeline.

---

## Phase 8: Portable JSON Import / Export & Schema Integrity Validator
- **Backend (`app/io_bundle.py`, wired into `app/main.py`):**
  - Endpoints:
    - `GET /api/pipelines/{pid}/export` -> returns full portable JSON bundle (`pipeline`, `rules`, `version: "1.0"`, `checksum`).
    - `POST /api/pipelines/import` -> validates schema & checksum/structure, imports as a new pipeline + rules, returns `201`/`200` with new pipeline ID (or `422`/`400` on invalid payload).
- **Frontend:**
  - Export/Import modal or drawer (`#tab-io`) with `#btn-export-json`, `#textarea-io-json`, `#btn-import-json`, `#btn-copy-json`.
- **Tests (`tests/test_phase8.py`):** Verify export round-trip import and invalid JSON rejection.

---

## Phase 9: Canvas Zoom/Pan Controls, Search & Keyboard Shortcuts
- **Frontend (`static/app.js`, `static/styles.css`):**
  - SVG zoom/pan toolbar: `#btn-zoom-in`, `#btn-zoom-out`, `#btn-zoom-reset`, `#zoom-level-label`.
  - Node search input `#input-node-search` that highlights matching nodes on the SVG DAG.
  - Compact/Expanded view toggle `#btn-toggle-compact` and Theme Accent toggle `#btn-toggle-accent`.
- **Backend:**
  - `GET /api/pipelines/{pid}/stats` -> returns node count, edge count, rule count, run count, avg duration, and pass rate.
- **Tests (`tests/test_phase9.py`):** Verify `/api/pipelines/{pid}/stats` accuracy.

---

## Phase 10: End-to-End Integration Hardening, Audit Summary & Polish
- **Backend & Frontend:**
  - `GET /api/system/summary` -> returns aggregate counts across all pipelines, runs, rules, and telemetry events.
  - Dashboard KPI strip (`#kpi-pipelines`, `#kpi-nodes`, `#kpi-runs`, `#kpi-rules`) updating live on every action.
  - Toast notification banner `#toast-banner` confirming every user action without blocking modals.
  - Full regression test suite (`tests/test_e2e_api.py`) covering all 10 phases cleanly with zero warnings or failures.
