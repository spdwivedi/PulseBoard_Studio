/** Interactive SVG DAG builder module for PulseBoard Studio. */

const NODE_W = 156;
const NODE_H = 66;

export function renderDagSvg(svg, graph, { selectedNodeId = null, searchQuery = "", zoom = 1.0, onSelectNode } = {}) {
  if (!svg || !graph) return;
  const nodes = graph.nodes || [];
  const edges = graph.edges || [];
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const q = (searchQuery || "").trim().toLowerCase();

  let inner = `<g transform="scale(${zoom})">`;
  for (const e of edges) {
    const s = byId[e.source];
    const t = byId[e.target];
    if (!s || !t) continue;
    const x1 = (s.x || 40) + NODE_W;
    const y1 = (s.y || 120) + NODE_H / 2;
    const x2 = t.x || 240;
    const y2 = (t.y || 120) + NODE_H / 2;
    const cx = (x1 + x2) / 2;
    inner += `<path class="dag-edge" d="M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}" />`;
  }

  for (const n of nodes) {
    const isSel = n.id === selectedNodeId;
    const isMatch = q && (String(n.label || "").toLowerCase().includes(q) || String(n.type || "").toLowerCase().includes(q));
    const cls = ["dag-node", isSel ? "selected" : "", isMatch ? "matched" : ""].filter(Boolean).join(" ");
    inner += `<g class="${cls}" data-node-id="${n.id}" transform="translate(${n.x || 40}, ${n.y || 120})">
      <rect width="${NODE_W}" height="${NODE_H}" rx="10"></rect>
      <circle cx="0" cy="${NODE_H / 2}" r="4.5" fill="#38bdf8"></circle>
      <circle cx="${NODE_W}" cy="${NODE_H / 2}" r="4.5" fill="#a855f7"></circle>
      <text x="14" y="26">${escapeXml(n.label || n.id)}</text>
      <text class="node-sub" x="14" y="48">${escapeXml((n.type || "step").toUpperCase())} · ${Number(n.latency_ms || 20)}ms</text>
    </g>`;
  }
  inner += "</g>";
  svg.innerHTML = inner;

  if (onSelectNode) {
    svg.querySelectorAll(".dag-node").forEach((el) => {
      el.addEventListener("click", () => onSelectNode(el.getAttribute("data-node-id")));
    });
  }
}

export function autoLayoutGraph(graph) {
  const nodes = graph.nodes || [];
  const edges = graph.edges || [];
  const indeg = Object.fromEntries(nodes.map((n) => [n.id, 0]));
  const adj = Object.fromEntries(nodes.map((n) => [n.id, []]));
  for (const e of edges) {
    if (adj[e.source] && indeg[e.target] !== undefined) {
      adj[e.source].push(e.target);
      indeg[e.target] += 1;
    }
  }
  const depth = {};
  const queue = nodes.filter((n) => indeg[n.id] === 0).map((n) => n.id);
  queue.forEach((id) => (depth[id] = 0));
  while (queue.length) {
    const u = queue.shift();
    for (const v of adj[u] || []) {
      depth[v] = Math.max(depth[v] || 0, (depth[u] || 0) + 1);
      indeg[v] -= 1;
      if (indeg[v] === 0) queue.push(v);
    }
  }
  const cols = {};
  nodes.forEach((n, idx) => {
    const col = depth[n.id] !== undefined ? depth[n.id] : idx % 4;
    cols[col] = cols[col] || [];
    cols[col].push(n);
  });
  Object.entries(cols).forEach(([colStr, list]) => {
    const col = Number(colStr);
    list.forEach((n, rowIdx) => {
      n.x = 40 + col * 215;
      n.y = 48 + rowIdx * 98;
    });
  });
}

function escapeXml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}
