const dagSvg = document.getElementById('dag-svg');
const inspector = document.getElementById('node-inspector');
let nodes = [];
let edges = [];
let selectedNodes = [];

function render() {
    dagSvg.innerHTML = '';
    edges.forEach(edge => {
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
        path.setAttribute('class', 'dag-edge');
        path.setAttribute('d', `M ${edge.x1} ${edge.y1} C ${edge.x1 + 50} ${edge.y1}, ${edge.x2 - 50} ${edge.y2}, ${edge.x2} ${edge.y2}`);
        path.setAttribute('fill', 'none');
        path.setAttribute('stroke', '#666');
        dagSvg.appendChild(path);
    });
    nodes.forEach(node => {
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.innerHTML = `<rect x="${node.x}" y="${node.y}" width="120" height="60" rx="5" fill="#fff" stroke="#333"/>
                       <text x="${node.x + 10}" y="${node.y + 25}" font-size="12">${node.label}</text>
                       <text x="${node.x + 10}" y="${node.y + 45}" font-size="10" fill="#666">${node.type}</text>`;
        g.onclick = () => selectNode(node);
        dagSvg.appendChild(g);
    });
}

function selectNode(node) {
    selectedNodes.push(node);
    if (selectedNodes.length > 2) selectedNodes.shift();
    document.getElementById('input-node-label').value = node.label;
    document.getElementById('input-node-latency').value = node.latency || 0;
}

document.getElementById('btn-add-source').onclick = () => nodes.push({id: Date.now(), type: 'source', label: 'New Source', x: 50, y: 50}) && render();
document.getElementById('btn-add-transform').onclick = () => nodes.push({id: Date.now(), type: 'transform', label: 'New Transform', x: 200, y: 50}) && render();
document.getElementById('btn-add-filter').onclick = () => nodes.push({id: Date.now(), type: 'filter', label: 'New Filter', x: 350, y: 50}) && render();
document.getElementById('btn-add-sink').onclick = () => nodes.push({id: Date.now(), type: 'sink', label: 'New Sink', x: 500, y: 50}) && render();

document.getElementById('btn-auto-layout').onclick = () => {
    nodes.forEach((n, i) => { n.x = 50 + (i * 150); n.y = 100; });
    render();
};

document.getElementById('btn-connect-selected').onclick = () => {
    if (selectedNodes.length === 2) {
        edges.push({x1: selectedNodes[0].x + 120, y1: selectedNodes[0].y + 30, x2: selectedNodes[1].x, y2: selectedNodes[1].y + 30});
        render();
    }
};

document.getElementById('btn-update-node').onclick = () => {
    const node = selectedNodes[selectedNodes.length - 1];
    node.label = document.getElementById('input-node-label').value;
    node.latency = document.getElementById('input-node-latency').value;
    render();
};

document.getElementById('btn-remove-node').onclick = () => {
    const id = selectedNodes[selectedNodes.length - 1].id;
    nodes = nodes.filter(n => n.id !== id);
    selectedNodes = [];
    render();
};