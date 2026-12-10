# PulseBoard_Studio — Benchmark Comparison Report (Run 3 Certification)

## Branch Summary

| Metric | `v1-antigravity-hybrid` | `v2-assistant-autonomous` |
|---|---|---|
| **Pytest Suite** | `18/18` PASS (`100%`) | `16/16` PASS (`100%`) |
| **Playwright Interactive E2E (`e2e_user_flows.json`)** | `9/9` PASS (`0` console/page/HTTP errors) | `9/9` PASS (`0` console/page/HTTP errors) |
| **SPD Vision Engine Audit** | `9.75 / 10.0` | `9.75 / 10.0` |
| **Hand-Patched App Code (Run 3)** | `0` lines (100% Assistant `tool-task` fix) | `0` lines (100% Assistant `tool-task` fix) |
| **Verified Tag** | `run2-e2e-green-v1` (`7f881c0`) | `run2-e2e-green` (`7a36615`) |

## Key Run 3 Fixes (Offloaded to `SPD Advance Assistant`)
- **`v1-antigravity-hybrid`:** Moved button `addEventListener` bindings ahead of async `fetch` calls and added `activePipeline` lazy-load guard in `static/app.js` (`atc-02b99d02b5`, `atc-62cb4c70a5`, `atc-60f4a346c2`, `atc-648c26c586`, `atc-daa931f036`).
- **`v2-assistant-autonomous`:** Aligned `#dom-id` contracts and container visibility (`#dag-svg`, `#kpi-pipelines`, `#run-history-list`) in `static/index.html` and `static/app.js` (`atc-725a04b835`, `atc-933ab38052`, `atc-26ece9e78c`, `atc-d2a773e359`).
