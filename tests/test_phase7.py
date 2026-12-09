import json
import os
import pytest
from fastapi.testclient import TestClient

@pytest.fixture(autouse=True)
def setup_test_db(tmp_path):
    db_path = tmp_path / "test_pulseboard_p7.db"
    os.environ["PULSEBOARD_DB_PATH"] = f"sqlite+aiosqlite:///{db_path}"
    from app.db import engine
    yield

def test_list_and_instantiate_templates():
    from app.main import app

    with TestClient(app) as client:
        # GET /api/templates
        res_list = client.get("/api/templates")
        assert res_list.status_code == 200
        templates = res_list.json()
        assert isinstance(templates, list)
        assert len(templates) >= 3

        template_ids = [t["id"] for t in templates]
        assert "etl-house" in template_ids or "etl_lakehouse" in template_ids or any("ETL" in t.get("name", "") for t in templates)

        target_template_id = templates[0]["id"]

        # POST /api/templates/{template_id}/instantiate
        res_inst = client.post(f"/api/templates/{target_template_id}/instantiate")
        assert res_inst.status_code in [200, 201]
        instantiated = res_inst.json()
        assert "id" in instantiated
        pid = instantiated["id"]
        assert instantiated["name"] is not None

        # Verify new pipeline can be retrieved
        res_pipe = client.get(f"/api/pipelines/{pid}")
        assert res_pipe.status_code == 200
        pipe_data = res_pipe.json()
        assert pipe_data["id"] == pid

        # Validate DAG of instantiated pipeline
        res_val = client.post(f"/api/pipelines/{pid}/validate")
        assert res_val.status_code == 200
        val_data = res_val.json()
        assert val_data.get("valid") is True

        # Execute instantiated pipeline
        res_exec = client.post(f"/api/pipelines/{pid}/execute")
        assert res_exec.status_code == 200
        exec_data = res_exec.json()
        assert exec_data.get("status") in ["success", "completed"]
        assert exec_data.get("pipeline_id") == pid