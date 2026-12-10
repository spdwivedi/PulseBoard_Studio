document.addEventListener('DOMContentLoaded', () => {
    const healthBadge = document.getElementById('health-badge');
    const pipelineSelect = document.getElementById('pipeline-select');
    const btnNewPipeline = document.getElementById('btn-new-pipeline');
    const btnSavePipeline = document.getElementById('btn-save-pipeline');
    const btnDeletePipeline = document.getElementById('btn-delete-pipeline');
    const btnRefreshAll = document.getElementById('btn-refresh-all');

    const activePipelineName = document.getElementById('active-pipeline-name');
    const activePipelineId = document.getElementById('active-pipeline-id');
    const inputEditDesc = document.getElementById('input-edit-desc');
    const inputEditJson = document.getElementById('input-edit-json');
    const dagGraphView = document.getElementById('dag-graph-view');

    const modalNewPipeline = document.getElementById('modal-new-pipeline');
    const btnCloseModal = document.getElementById('btn-close-modal');
    const btnCloseModalFooter = document.getElementById('btn-close-modal-footer');
    const btnCreateConfirm = document.getElementById('btn-create-pipeline-confirm');
    const inputPipelineName = document.getElementById('input-pipeline-name');
    const inputPipelineDesc = document.getElementById('input-pipeline-desc');

    let pipelinesCache = [];
    let currentPipeline = null;

    // Check health
    async function checkHealth() {
        try {
            const res = await fetch('/api/health');
            const data = await res.json();
            if (data.status === 'ok') {
                healthBadge.textContent = `Online (${data.db_mode.toUpperCase()})`;
                healthBadge.style.color = 'var(--success)';
            } else {
                healthBadge.textContent = 'Degraded';
                healthBadge.style.color = 'var(--danger)';
            }
        } catch (err) {
            healthBadge.textContent = 'Offline';
            healthBadge.style.color = 'var(--danger)';
        }
    }

    // Load Pipelines
    async function loadPipelines(selectId = null) {
        try {
            const res = await fetch('/api/pipelines');
            pipelinesCache = await res.json();
            
            pipelineSelect.innerHTML = '';
            if (pipelinesCache.length === 0) {
                pipelineSelect.innerHTML = '<option value="">No pipelines available</option>';
                clearActivePipeline();
                return;
            }

            pipelinesCache.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.id;
                opt.textContent = `${p.id}: ${p.name}`;
                pipelineSelect.appendChild(opt);
            });

            const targetId = selectId || pipelinesCache[0].id;
            pipelineSelect.value = targetId;
            selectPipeline(targetId);
        } catch (err) {
            console.error('Failed to load pipelines:', err);
        }
    }

    function selectPipeline(id) {
        currentPipeline = pipelinesCache.find(p => p.id == id);
        if (!currentPipeline) return;

        activePipelineName.textContent = currentPipeline.name;
        activePipelineId.textContent = `ID: ${currentPipeline.id}`;
        inputEditDesc.value = currentPipeline.description || '';
        
        let parsedJson = {};
        try {
            parsedJson = JSON.parse(currentPipeline.graph_json || '{}');
            inputEditJson.value = JSON.stringify(parsedJson, null, 2);
        } catch (e) {
            inputEditJson.value = currentPipeline.graph_json || '{}';
        }

        renderDAG(parsedJson);
    }

    function clearActivePipeline() {
        currentPipeline = null;
        activePipelineName.textContent = 'No Pipeline Selected';
        activePipelineId.textContent = 'ID: -';
        inputEditDesc.value = '';
        inputEditJson.value = '{}';
        dagGraphView.innerHTML = '<span style="color:var(--text-muted)">No active pipeline DAG</span>';
    }

    function renderDAG(graphObj) {
        dagGraphView.innerHTML = '';
        const nodes = graphObj.nodes || [];
        if (nodes.length === 0) {
            dagGraphView.innerHTML = '<span style="color:var(--text-muted)">Empty pipeline graph specification</span>';
            return;
        }

        nodes.forEach((node, idx) => {
            const nodeEl = document.createElement('div');
            nodeEl.className = 'dag-node';
            nodeEl.innerHTML = `
                <div class="dag-node-title">${node.label || node.id}</div>
                <div class="dag-node-type">${node.type || 'node'}</div>
            `;
            dagGraphView.appendChild(nodeEl);

            if (idx < nodes.length - 1) {
                const arrowEl = document.createElement('div');
                arrowEl.className = 'dag-arrow';
                arrowEl.textContent = '→';
                dagGraphView.appendChild(arrowEl);
            }
        });
    }

    // Event Listeners
    pipelineSelect.addEventListener('change', (e) => {
        selectPipeline(e.target.value);
    });

    btnRefreshAll.addEventListener('click', () => {
        checkHealth();
        loadPipelines(pipelineSelect.value);
    });

    btnNewPipeline.addEventListener('click', () => {
        inputPipelineName.value = '';
        inputPipelineDesc.value = '';
        modalNewPipeline.classList.add('active');
    });

    const closeModal = () => modalNewPipeline.classList.remove('active');
    btnCloseModal.addEventListener('click', closeModal);
    btnCloseModalFooter.addEventListener('click', closeModal);

    btnCreateConfirm.addEventListener('click', async () => {
        const name = inputPipelineName.value.trim();
        const description = inputPipelineDesc.value.trim();
        if (!name) {
            alert('Please provide a pipeline name.');
            return;
        }

        const defaultGraph = {
            nodes: [
                { id: "start", label: "Start Node", type: "source" },
                { id: "process", label: "Processor", type: "process" },
                { id: "end", label: "Sink", type: "sink" }
            ],
            edges: [
                { source: "start", target: "process" },
                { source: "process", target: "end" }
            ]
        };

        try {
            const res = await fetch('/api/pipelines', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, description, graph: defaultGraph })
            });
            if (res.ok) {
                const newP = await res.json();
                closeModal();
                await loadPipelines(newP.id);
            } else {
                alert('Failed to create pipeline');
            }
        } catch (err) {
            console.error(err);
            alert('Error creating pipeline');
        }
    });

    btnSavePipeline.addEventListener('click', async () => {
        if (!currentPipeline) return;
        
        let graphJsonStr = inputEditJson.value;
        try {
            // Validate JSON
            const parsed = JSON.parse(graphJsonStr);
            graphJsonStr = JSON.stringify(parsed);
        } catch (e) {
            alert('Invalid JSON specification in Studio Inspector.');
            return;
        }

        const payload = {
            description: inputEditDesc.value,
            graph_json: graphJsonStr
        };

        try {
            const res = await fetch(`/api/pipelines/${currentPipeline.id}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            if (res.ok) {
                const updated = await res.json();
                await loadPipelines(updated.id);
                alert('Pipeline saved successfully!');
            } else {
                alert('Failed to save pipeline.');
            }
        } catch (err) {
            console.error(err);
            alert('Error saving pipeline');
        }
    });

    btnDeletePipeline.addEventListener('click', async () => {
        if (!currentPipeline) return;
        if (!confirm(`Are you sure you want to delete pipeline "${currentPipeline.name}"?`)) return;

        try {
            const res = await fetch(`/api/pipelines/${currentPipeline.id}`, {
                method: 'DELETE'
            });
            if (res.status === 204 || res.ok) {
                await loadPipelines();
            } else {
                alert('Failed to delete pipeline');
            }
        } catch (err) {
            console.error(err);
            alert('Error deleting pipeline');
        }
    });

    // Validate DAG
    document.getElementById('btn-validate-dag').addEventListener('click', async () => {
        if (!currentPipeline) return;
        const banner = document.getElementById('dag-status-banner');
        banner.textContent = 'Validating...';
        try {
            const res = await fetch(`/api/pipelines/${currentPipeline.id}/validate`, { method: 'POST' });
            const data = await res.json();
            banner.textContent = data.valid ? 'DAG is Valid' : `Error: ${data.error || 'Invalid'}`;
        } catch (e) { banner.textContent = 'Validation failed'; }
    });

    // Add Rule
    document.getElementById('btn-add-rule').addEventListener('click', () => {
        const name = document.getElementById('input-rule-name').value;
        if (!name) return;
        const list = document.getElementById('tab-rules');
        const ruleEl = document.createElement('div');
        ruleEl.className = 'rule-item';
        ruleEl.textContent = name;
        document.body.appendChild(ruleEl);
    });

    // Initial load
    checkHealth();
    loadPipelines();
});