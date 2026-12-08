const state = {
  pipelines: [],
  activePipeline: null,
  selectedNodeId: null,
};

export function showToast(msg) {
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
  const kpiPipelines = document.getElementById("kpi-pipelines");
  const kpiNodes = document.getElementById("kpi-nodes");
  if (kpiPipelines) kpiPipelines.textContent = String(state.pipelines.length);
  if (kpiNodes) kpiNodes.textContent = String(state.activePipeline?.graph?.nodes?.length || 0);
}

function renderBasicSvg() {
  const svg = document.getElementById("dag-svg");
  if (!svg || !state.activePipeline) return;
  const g = state.activePipeline.graph || { nodes: [], edges: [] };
  const byId = Object.fromEntries((g.nodes || []).map((n) => [n.id, n]));
  let html = "";
  for (const e of g.edges || []) {
    const s = byId[e.source];
    const t = byId[e.target];
    if (!s || !t) continue;
    const x1 = (s.x || 60) + 150;
    const y1 = (s.y || 120) + 32;
    const x2 = t.x || 260;
    const y2 = (t.y || 120) + 32;
    const cx = (x1 + x2) / 2;
    html += `<path class="dag-edge" d="M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}" />`;
  }
  for (const n of g.nodes || []) {
    const cls = n.id === state.selectedNodeId ? "dag-node selected" : "dag-node";
    html += `<g class="${cls}" data-node-id="${n.id}" transform="translate(${n.x || 60}, ${n.y || 120})">
      <rect width="150" height="64" rx="10"></rect>
      <text x="12" y="26">${n.label}</text>
      <text class="node-sub" x="12" y="46">${(n.type || "step").toUpperCase()} · ${n.latency_ms || 20}ms</text>
    </g>`;
  }
  svg.innerHTML = html;
}

async function loadPipelines(selectId = null) {
  const data = await api("/api/pipelines");
  state.pipelines = data.pipelines || [];
  if (selectId != null) {
    state.activePipeline = state.pipelines.find((p) => p.id === Number(selectId)) || state.pipelines[0] || null;
  } else if (!state.activePipeline || !state.pipelines.some((p) => p.id === state.activePipeline.id)) {
    state.activePipeline = state.pipelines[0] || null;
  }
  renderPipelineSelect();
  renderBasicSvg();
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
    });
  }
}

async function init() {
  wireTabs();
  const health = await api("/api/health");
  const hb = document.getElementById("health-badge");
  if (hb) hb.textContent = `WAL ${health.status.toUpperCase()}`;
  await loadPipelines();

  document.getElementById("pipeline-select")?.addEventListener("change", (e) => {
    loadPipelines(Number(e.target.value));
  });
  document.getElementById("btn-new-pipeline")?.addEventListener("click", () => {
    document.getElementById("modal-new-pipeline")?.classList.remove("hidden");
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
  });
  document.getElementById("btn-delete-pipeline")?.addEventListener("click", async () => {
    if (!state.activePipeline) return;
    await api(`/api/pipelines/${state.activePipeline.id}`, { method: "DELETE" });
    state.activePipeline = null;
    await loadPipelines();
    showToast("Pipeline deleted");
  });
  document.getElementById("btn-refresh-all")?.addEventListener("click", async () => {
    await loadPipelines(state.activePipeline?.id);
    showToast("Workspace refreshed");
  });
}

window.addEventListener("DOMContentLoaded", init);
