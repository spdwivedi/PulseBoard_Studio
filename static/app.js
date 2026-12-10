import { autoLayoutGraph, renderDagSvg } from "/static/dag.js";

const state = {
  pipelines: [],
  activePipeline: null,
  selectedNodeId: null,
  prevSelectedNodeId: null,
  zoom: 1.0,
  searchQuery: "",
  undoStack: [],
  redoStack: [],
  telemetryFilter: "ALL",
};

function showToast(msg) {
  const el = document.getElementById("toast-banner");
  if (!el) return;
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2600);
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
    ...opts,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`HTTP ${res.status}: ${err}`);
  }
  return res.json();
}

async function refreshSystemSummary() {
  try {
    const summary = await api("/api/system/summary");
    const kpiPipelines = document.getElementById("kpi-pipelines");
    const kpiNodes = document.getElementById("kpi-nodes");
    const kpiRuns = document.getElementById("kpi-runs");
    const kpiRules = document.getElementById("kpi-rules");

    if (kpiPipelines && summary.pipelines !== undefined) {
      kpiPipelines.textContent = String(summary.pipelines);
    }
    if (kpiNodes && summary.nodes !== undefined) {
      kpiNodes.textContent = String(summary.nodes);
    }
    if (kpiRuns && summary.runs !== undefined) {
      kpiRuns.textContent = String(summary.runs);
    }
    if (kpiRules && summary.rules !== undefined) {
      kpiRules.textContent = String(summary.rules);
    }
  } catch (e) {
    // Fallback if summary endpoint is not reachable or still loading
    const kpiPipelines = document.getElementById("kpi-pipelines");
    const kpiNodes = document.getElementById("kpi-nodes");
    const kpiRuns = document.getElementById("kpi-runs");
    const kpiRules = document.getElementById("kpi-rules");
    if (kpiPipelines) kpiPipelines.textContent = String(state.pipelines.length);
    if (kpiNodes) kpiNodes.textContent = String(state.activePipeline?.graph?.nodes?.length || 0);
  }
}

function updateHistoryBadge() {
  const badge = document.getElementById("history-depth-badge");
  if (badge) {
    badge.textContent = `${state.undoStack.length}/${state.redoStack.length}`;
  }
}

function pushUndoState() {
  if (!state.activePipeline?.graph) return;
  state.undoStack.push(JSON.parse(JSON.stringify(state.activePipeline.graph)));
  state.redoStack = [];
  updateHistoryBadge();
}

function renderPipelineSelect() {
  const sel = document.getElementById("pipeline-select");
  if (!sel) return;
  sel.innerHTML = "";
  for (const p of state.pipelines) {
    const opt = document.createElement("option");
    opt.value = String(p.id);
    opt.textContent = p.name;
    if (state.activePipeline && p.id === state.activePipeline.id) opt.selected = true;
    sel.appendChild(opt);
  }
  refreshSystemSummary();
}

function selectNode(nodeId) {
  if (state.selectedNodeId && state.selectedNodeId !== nodeId) {
    state.prevSelectedNodeId = state.selectedNodeId;
  }
  state.selectedNodeId = nodeId;
  const node = (state.activePipeline?.graph?.nodes || []).find((n) => n.id === nodeId);
  if (node) {
    const lbl = document.getElementById("input-node-label");
    const lat = document.getElementById("input-node-latency");
    if (lbl) lbl.value = node.label || "";
    if (lat) lat.value = String(node.latency_ms ?? 25);
  }
  renderBasicSvg();
}

function renderBasicSvg() {
  const svg = document.getElementById("dag-svg");
  if (!svg || !state.activePipeline) return;
  const g = state.activePipeline.graph || { nodes: [], edges: [] };
  renderDagSvg(svg, g, {
    selectedNodeId: state.selectedNodeId,
    searchQuery: state.searchQuery,
    zoom: state.zoom,
    onSelectNode: selectNode,
  });
  refreshSystemSummary();
}

function addNode(type) {
  if (!state.activePipeline) return;
  pushUndoState();
  const g = state.activePipeline.graph || (state.activePipeline.graph = { nodes: [], edges: [] });
  const idx = g.nodes.length + 1;
  const id = `n${Date.now().toString(36).slice(-4)}_${idx}`;
  const labels = { source: "Event Source", transform: "Transform Step", filter: "Rule Filter", sink: "Output Sink" };
  const node = {
    id,
    label: `${labels[type] || "Node"} ${idx}`,
    type,
    x: 50 + ((idx - 1) % 4) * 210,
    y: 55 + Math.floor((idx - 1) / 4) * 100,
    latency_ms: 20 + idx * 5,
  };
  g.nodes.push(node);
  selectNode(id);
  showToast(`Added ${type} node "${node.label}"`);
  refreshSystemSummary();
}

async function persistActiveGraph() {
  if (!state.activePipeline) return;
  await api(`/api/pipelines/${state.activePipeline.id}`, {
    method: "PUT",
    body: JSON.stringify({
      name: state.activePipeline.name,
      description: state.activePipeline.description,
      graph: state.activePipeline.graph,
    }),
  });
  refreshSystemSummary();
}

async function loadRuns() {
  if (!state.activePipeline) return;
  const data = await api(`/api/pipelines/${state.activePipeline.id}/runs`);
  const list = document.getElementById("run-history-list");
  const runs = data.runs || [];
  refreshSystemSummary();
  if (!list) return;
  if (!runs.length) {
    list.innerHTML = `<p class="muted">No executions yet.</p>`;
    return;
  }
  list.innerHTML = runs
    .map(
      (r) => `<div class="list-item"><span>Run #${r.id} · ${r.status.toUpperCase()}</span><span>${r.duration_ms}ms (${(r.steps || []).length} steps)</span></div>`
    )
    .join("");
}

async function loadPipelines(selectId = null) {
  const data = await api("/api/pipelines");
  state.pipelines = data.pipelines || [];
  const prevId = state.activePipeline?.id;
  if (selectId != null) {
    state.activePipeline = state.pipelines.find((p) => p.id === Number(selectId)) || state.pipelines[0] || null;
  } else if (!state.activePipeline || !state.pipelines.some((p) => p.id === state.activePipeline.id)) {
    state.activePipeline = state.pipelines[0] || null;
  }
  if (prevId !== state.activePipeline?.id) {
    state.undoStack = [];
    state.redoStack = [];
    updateHistoryBadge();
  }
  renderPipelineSelect();
  renderBasicSvg();
  await loadRuns();
  await loadTelemetry();
  refreshSystemSummary();
}

function wireTabs() {
  const tabs = [
    ["tab-inspector", "pane-inspector"],
    ["tab-rules", "pane-rules"],
    ["tab-telemetry", "pane-telemetry"],
    ["tab-io", "pane-io"],
  ];
  for (const [btnId, paneId] of tabs) {
    const btn = document.getElementById(btnId);
    if (!btn) continue;
    btn.addEventListener("click", () => {
      for (const [b, p] of tabs) {
        document.getElementById(b)?.classList.toggle("active", b === btnId);
        document.getElementById(p)?.classList.toggle("active", p === paneId);
      }
      if (btnId === "tab-telemetry") {
        loadTelemetry();
      }
    });
  }
}

function renderTelemetrySparkline(latencies) {
  const canvas = document.getElementById("telemetry-canvas");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const width = canvas.width || 300;
  const height = canvas.height || 100;
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#111827";
  ctx.fillRect(0, 0, width, height);
  if (!latencies || latencies.length === 0) {
    ctx.fillStyle = "#6b7280";
    ctx.font = "12px sans-serif";
    ctx.fillText("No latency samples", 15, height / 2);
    return;
  }
  const maxVal = Math.max(...latencies, 50);
  const minVal = 0;
  const stepX = width / Math.max(latencies.length - 1, 1);
  ctx.beginPath();
  ctx.strokeStyle = "#10b981";
  ctx.lineWidth = 2;
  latencies.forEach((val, idx) => {
    const x = idx * stepX;
    const y = height - ((val - minVal) / (maxVal - minVal || 1)) * (height - 20) - 10;
    if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();
  ctx.lineTo(width, height);
  ctx.lineTo(0, height);
  ctx.fillStyle = "rgba(16, 185, 129, 0.1)";
  ctx.fill();
}

async function loadTelemetry() {
  if (!state.activePipeline) return;
  const filter = state.telemetryFilter || "ALL";
  const res = await api(`/api/pipelines/${state.activePipeline.id}/telemetry?level=${filter}`);
  const events = res.events || [];
  const list = document.getElementById("telemetry-list");
  if (list) {
    if (!events.length) {
      list.innerHTML = `<p class="muted">No telemetry events recorded for level ${filter}.</p>`;
    } else {
      list.innerHTML = events
        .map(
          (ev) => `
        <div class="list-item telemetry-item-${ev.level.toLowerCase()}">
          <div>
            <strong>[${ev.level}]</strong> ${ev.message}
            <div class="muted">Node: ${ev.node_id || "global"} · ${new Date(ev.created_at).toLocaleTimeString()}</div>
          </div>
          <div><code>${ev.metric_val}ms</code></div>
        </div>`
        )
        .join("");
    }
  }
  renderTelemetrySparkline(events.map((e) => e.metric_val || 25));
  refreshSystemSummary();
}

async function init() {
  wireTabs();

  // Attach listeners first
  document.getElementById("pipeline-select")?.addEventListener("change", (e) => {
    loadPipelines(Number(e.target.value));
  });
  document.getElementById("btn-new-pipeline")?.addEventListener("click", () => {
    const modal = document.getElementById("modal-new-pipeline");
    if (modal) {
      modal.classList.remove("hidden");
      modal.style.display = 'flex';
    }
  });
  document.getElementById("btn-close-modal")?.addEventListener("click", () => {
    document.getElementById("modal-new-pipeline")?.classList.add("hidden");
  });
  document.getElementById("btn-create-pipeline-confirm")?.addEventListener("click", async () => {
    const name = document.getElementById("input-pipeline-name")?.value?.trim();
    const description = document.getElementById("input-pipeline-desc")?.value?.trim() || "";
    if (!name) return;
    const res = await api("/api/pipelines", { method: "POST", body: JSON.stringify({ name, description }) });
    document.getElementById("modal-new-pipeline")?.classList.add("hidden");
    await loadPipelines(res.pipeline.id);
    showToast(`Created pipeline "${res.pipeline.name}"`);
    refreshSystemSummary();
  });
  document.getElementById("btn-save-pipeline")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await api(`/api/pipelines/${state.activePipeline.id}`, {
      method: "PUT",
      body: JSON.stringify({
        name: state.activePipeline.name,
        description: state.activePipeline.description,
        graph: state.activePipeline.graph,
      }),
    });
    showToast("Pipeline graph saved");
    refreshSystemSummary();
  });
  document.getElementById("btn-delete-pipeline")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await api(`/api/pipelines/${state.activePipeline.id}`, { method: "DELETE" });
    state.activePipeline = null;
    await loadPipelines();
    showToast("Pipeline deleted");
    refreshSystemSummary();
  });
  document.getElementById("btn-refresh-all")?.addEventListener("click", async () => {
    await loadPipelines(state.activePipeline?.id);
    await refreshSystemSummary();
    showToast("Workspace refreshed");
  });

  document.getElementById("btn-add-source")?.addEventListener("click", () => addNode("source"));
  document.getElementById("btn-add-transform")?.addEventListener("click", () => addNode("transform"));
  document.getElementById("btn-add-filter")?.addEventListener("click", () => addNode("filter"));
  document.getElementById("btn-add-sink")?.addEventListener("click", () => addNode("sink"));

  document.getElementById("btn-update-node")?.addEventListener("click", async () => {
    const node = (state.activePipeline?.graph?.nodes || []).find((n) => n.id === state.selectedNodeId);
    if (!node) return;
    pushUndoState();
    node.label = document.getElementById("input-node-label")?.value?.trim() || node.label;
    node.latency_ms = Number(document.getElementById("input-node-latency")?.value || node.latency_ms);
    renderBasicSvg();
    await persistActiveGraph();
    showToast(`Updated node "${node.label}"`);
    refreshSystemSummary();
  });

  document.getElementById("btn-remove-node")?.addEventListener("click", async () => {
    if (!state.activePipeline || !state.selectedNodeId) return;
    pushUndoState();
    const g = state.activePipeline.graph;
    g.nodes = (g.nodes || []).filter((n) => n.id !== state.selectedNodeId);
    g.edges = (g.edges || []).filter((e) => e.source !== state.selectedNodeId && e.target !== state.selectedNodeId);
    state.selectedNodeId = null;
    renderBasicSvg();
    await persistActiveGraph();
    showToast("Removed selected node");
    refreshSystemSummary();
  });

  document.getElementById("btn-auto-layout")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    pushUndoState();
    autoLayoutGraph(state.activePipeline.graph);
    renderBasicSvg();
    await persistActiveGraph();
    showToast("Applied topological auto-layout");
    refreshSystemSummary();
  });

  document.getElementById("btn-connect-selected")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    const g = state.activePipeline.graph || { nodes: [], edges: [] };
    const nodes = g.nodes || [];
    let src = state.prevSelectedNodeId;
    let dst = state.selectedNodeId;
    if ((!src || !dst || src === dst) && nodes.length >= 2) {
      src = nodes[nodes.length - 2].id;
      dst = nodes[nodes.length - 1].id;
    }
    if (src && dst && src !== dst) {
      const exists = (g.edges || []).some((e) => e.source === src && e.target === dst);
      if (!exists) {
        pushUndoState();
        g.edges.push({ id: `e_${Date.now().toString(36).slice(-4)}`, source: src, target: dst });
        renderBasicSvg();
        await persistActiveGraph();
        showToast(`Connected ${src} -> ${dst}`);
        refreshSystemSummary();
      }
    }
  });

  document.getElementById("btn-validate-dag")?.addEventListener("click", async () => {
    let pipeline = state.activePipeline;
    if (!pipeline && state.pipelines?.length > 0) pipeline = state.pipelines[0];
    if (!pipeline) {
      const res = await api("/api/pipelines");
      if (res.pipelines?.length > 0) pipeline = res.pipelines[0];
    }
    if (!pipeline) return;
    const banner = document.getElementById("dag-status-banner");
    try {
      await persistActiveGraph();
      const res = await api(`/api/pipelines/${pipeline.id}/validate`, { method: "POST" });
      if (banner) banner.textContent = res.valid ? "DAG Valid — OK" : `DAG Invalid: ${res.errors ? res.errors.join(", ") : "Cycle detected"}`;
      showToast(res.valid ? "DAG topology validated" : "Cycle detected in DAG");
    } catch (e) {
      if (banner) banner.textContent = "DAG Validation Error";
      showToast("Validation failed");
    }
    refreshSystemSummary();
  });

  document.getElementById("btn-run-pipeline")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await persistActiveGraph();
    const res = await api(`/api/pipelines/${state.activePipeline.id}/execute`, { method: "POST" });
    const banner = document.getElementById("dag-status-banner");
    if (banner) banner.textContent = `Run #${res.run_id} Completed in ${res.duration_ms}ms (${res.steps.length} steps)`;
    await loadRuns();
    showToast(`Executed Run #${res.run_id} (${res.duration_ms}ms)`);
    refreshSystemSummary();
  });

  document.getElementById("btn-undo")?.addEventListener("click", async () => {
    if (!state.activePipeline || state.undoStack.length === 0) return;
    const currentGraph = JSON.parse(JSON.stringify(state.activePipeline.graph));
    state.redoStack.push(currentGraph);
    const prevGraph = state.undoStack.pop();
    state.activePipeline.graph = prevGraph;
    updateHistoryBadge();
    renderBasicSvg();
    await persistActiveGraph();
    showToast("Undo command executed");
    refreshSystemSummary();
  });

  document.getElementById("btn-redo")?.addEventListener("click", async () => {
    if (!state.activePipeline || state.redoStack.length === 0) return;
    const currentGraph = JSON.parse(JSON.stringify(state.activePipeline.graph));
    state.undoStack.push(currentGraph);
    const nextGraph = state.redoStack.pop();
    state.activePipeline.graph = nextGraph;
    updateHistoryBadge();
    renderBasicSvg();
    await persistActiveGraph();
    showToast("Redo command executed");
    refreshSystemSummary();
  });

  document.getElementById("btn-snapshot-save")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await persistActiveGraph();
    const label = `Checkpoint ${new Date().toLocaleTimeString()}`;
    await api(`/api/pipelines/${state.activePipeline.id}/snapshots`, {
      method: "POST",
      body: JSON.stringify({ label, graph: state.activePipeline.graph }),
    });
    showToast("Snapshot checkpoint saved");
    refreshSystemSummary();
  });

  document.getElementById("btn-snapshot-restore")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    pushUndoState();
    const res = await api(`/api/pipelines/${state.activePipeline.id}/snapshots/restore`, { method: "POST" });
    if (res.snapshot?.graph) {
      state.activePipeline.graph = res.snapshot.graph;
    } else if (res.graph) {
      state.activePipeline.graph = res.graph;
    } else {
      await loadPipelines(state.activePipeline.id);
    }
    renderBasicSvg();
    showToast("Snapshot checkpoint restored");
    refreshSystemSummary();
  });

  async function loadRules() {
    if (!state.activePipeline) await loadPipelines();
    if (!state.activePipeline) return;
    const res = await api(`/api/pipelines/${state.activePipeline.id}/rules`);
    const rules = res.rules || [];
    const kpiRules = document.getElementById("kpi-rules");
    if (kpiRules) kpiRules.textContent = String(rules.filter((r) => r.enabled).length);
    const list = document.getElementById("rules-list");
    if (!list) return;
    if (!rules.length) {
      list.innerHTML = `<p class="muted">No automation rules configured.</p>`;
      return;
    }
    list.innerHTML = rules
      .map(
        (r) => `
      <div class="list-item" data-rule-id="${r.id}">
        <div>
          <strong>${r.name}</strong>
          <div class="muted">${r.condition_expr} → <code>${r.action_type}</code></div>
        </div>
        <div class="btn-row">
          <button class="btn btn-sm btn-ghost btn-toggle-rule" data-id="${r.id}" type="button">${r.enabled ? "Disable" : "Enable"}</button>
          <button class="btn btn-sm btn-danger btn-del-rule" data-id="${r.id}" type="button">Del</button>
        </div>
      </div>`
      )
      .join("");
    list.querySelectorAll(".btn-toggle-rule").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api(`/api/rules/${btn.getAttribute("data-id")}/toggle`, { method: "PATCH" });
        await loadRules();
        showToast("Toggled automation rule");
        refreshSystemSummary();
      });
    });
    list.querySelectorAll(".btn-del-rule").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api(`/api/rules/${btn.getAttribute("data-id")}`, { method: "DELETE" });
        await loadRules();
        showToast("Deleted automation rule");
        refreshSystemSummary();
      });
    });
    refreshSystemSummary();
  }

  document.getElementById("tab-rules")?.addEventListener("click", () => {
    loadRules();
  });

  document.getElementById("btn-add-rule")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    const nameEl = document.getElementById("input-rule-name");
    const exprEl = document.getElementById("input-rule-expr");
    const actEl = document.getElementById("select-rule-action");
    const name = (nameEl?.value || "").trim() || "Latency Guard";
    const condition_expr = (exprEl?.value || "").trim() || "latency_ms > 50";
    const action_type = actEl?.value || "notify";
    await api(`/api/pipelines/${state.activePipeline.id}/rules`, {
      method: "POST",
      body: JSON.stringify({ name, condition_expr, action_type }),
    });
    if (nameEl) nameEl.value = "";
    if (exprEl) exprEl.value = "";
    await loadRules();
    showToast(`Added rule '${name}'`);
    refreshSystemSummary();
  });

  document.getElementById("btn-eval-rules")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    const res = await api(`/api/pipelines/${state.activePipeline.id}/rules/evaluate`, { method: "POST" });
    showToast(`Evaluated ${res.evaluated} rule(s): ${res.triggered_count} triggered`);
    refreshSystemSummary();
  });

  document.getElementById("btn-filter-all")?.addEventListener("click", () => {
    state.telemetryFilter = "ALL";
    loadTelemetry();
    showToast("Filtered telemetry: ALL");
  });
  document.getElementById("btn-filter-warn")?.addEventListener("click", () => {
    state.telemetryFilter = "WARN";
    loadTelemetry();
    showToast("Filtered telemetry: WARN");
  });
  document.getElementById("btn-filter-error")?.addEventListener("click", () => {
    state.telemetryFilter = "ERROR";
    loadTelemetry();
    showToast("Filtered telemetry: ERROR");
  });
  document.getElementById("btn-emit-pulse")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    const nodes = state.activePipeline?.graph?.nodes || [];
    const sampleNode = nodes.length > 0 ? nodes[Math.floor(Math.random() * nodes.length)] : null;
    const levels = ["INFO", "WARN", "ERROR"];
    const level = levels[Math.floor(Math.random() * levels.length)];
    const latency_ms = Math.floor(Math.random() * 120) + 10;
    await api(`/api/pipelines/${state.activePipeline.id}/telemetry/emit`, {
      method: "POST",
      body: JSON.stringify({
        level,
        message: `Synthetic telemetry pulse injected (${level.toLowerCase()})`,
        metric_val: latency_ms,
        node_id: sampleNode ? sampleNode.id : "n_synthetic",
      }),
    });
    await loadTelemetry();
    showToast("Emitted synthetic telemetry pulse");
    refreshSystemSummary();
  });
  document.getElementById("btn-clear-telemetry")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await api(`/api/pipelines/${state.activePipeline.id}/telemetry`, { method: "DELETE" });
    await loadTelemetry();
    showToast("Cleared telemetry log");
    refreshSystemSummary();
  });

  // Phase 8: Portable JSON Import / Export
  document.getElementById("btn-export-json")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    const res = await api(`/api/pipelines/${state.activePipeline.id}/export`);
    document.getElementById("textarea-io-json").value = JSON.stringify(res, null, 2);
    showToast("Pipeline exported to JSON");
    refreshSystemSummary();
  });

  document.getElementById("btn-import-json")?.addEventListener("click", async () => {
    const jsonStr = document.getElementById("textarea-io-json").value;
    try {
      const payload = JSON.parse(jsonStr);
      await api("/api/pipelines/import", {
        method: "POST",
        body: JSON.stringify(payload)
      });
      await loadPipelines();
      showToast("Pipeline imported successfully");
      refreshSystemSummary();
    } catch (e) {
      showToast("Import failed: " + e.message);
    }
  });

  document.getElementById("btn-copy-json")?.addEventListener("click", () => {
    const el = document.getElementById("textarea-io-json");
    el.select();
    document.execCommand("copy");
    showToast("Copied to clipboard");
  });

  async function loadTemplates() {
    const box = document.getElementById("templates-list");
    if (!box) return;
    const res = await api("/api/templates");
    const tpls = res.templates || [];
    box.innerHTML =
      `<button id="btn-load-templates" class="btn btn-ghost" type="button">Reload Templates</button>` +
      tpls
        .map(
          (t) =>
            `<button id="btn-clone-${t.id}" class="btn btn-sm btn-accent btn-clone-template" data-template-id="${t.id}" type="button">Clone: ${t.name}</button>`
        )
        .join("");
    document.getElementById("btn-load-templates")?.addEventListener("click", loadTemplates);
    box.querySelectorAll(".btn-clone-template").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const tid = btn.getAttribute("data-template-id");
        const created = await api(`/api/templates/${tid}/instantiate`, { method: "POST" });
        const pipe = created.pipeline;
        if (pipe) {
          await loadPipelines(pipe.id);
          showToast(`Cloned template '${pipe.name}'`);
          refreshSystemSummary();
        }
      });
    });
  }
  document.getElementById("btn-load-templates")?.addEventListener("click", loadTemplates);
  await loadTemplates();

  // Phase 9: Canvas Zoom/Pan Controls, Search, Compact & Accent Toggles
  let zoomPct = 100;
  function applyZoom() {
    const svg = document.getElementById("dag-svg");
    const lbl = document.getElementById("zoom-level-label");
    const scale = zoomPct / 100;
    const vbW = Math.round(960 / scale);
    const vbH = Math.round(420 / scale);
    if (svg) svg.setAttribute("viewBox", `0 0 ${vbW} ${vbH}`);
    if (lbl) lbl.textContent = `${zoomPct}%`;
  }
  document.getElementById("btn-zoom-in")?.addEventListener("click", () => {
    zoomPct = Math.min(200, zoomPct + 15);
    applyZoom();
  });
  document.getElementById("btn-zoom-out")?.addEventListener("click", () => {
    zoomPct = Math.max(50, zoomPct - 15);
    applyZoom();
  });
  document.getElementById("btn-zoom-reset")?.addEventListener("click", () => {
    zoomPct = 100;
    applyZoom();
    showToast("Canvas zoom reset to 100%");
  });
  document.getElementById("input-node-search")?.addEventListener("input", (e) => {
    const q = (e.target.value || "").trim().toLowerCase();
    document.querySelectorAll("#dag-svg .dag-node").forEach((el) => {
      const txt = (el.textContent || "").toLowerCase();
      el.style.opacity = !q || txt.includes(q) ? "1" : "0.25";
    });
  });
  document.getElementById("btn-toggle-compact")?.addEventListener("click", () => {
    document.body.classList.toggle("compact-mode");
    showToast(document.body.classList.contains("compact-mode") ? "Compact view enabled" : "Expanded view enabled");
  });
  document.getElementById("btn-toggle-accent")?.addEventListener("click", () => {
    document.body.classList.toggle("accent-alt");
    showToast("Toggled theme accent");
  });

  await loadRules();
  updateHistoryBadge();
  await refreshSystemSummary();
}

window.addEventListener("DOMContentLoaded", init);