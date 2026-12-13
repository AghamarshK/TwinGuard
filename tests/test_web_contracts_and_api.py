"""Contract tests for W0 web exports and FastAPI endpoint/WebSocket tests for W1."""

from pathlib import Path

from fastapi.testclient import TestClient

from twinguard.web.api import create_app
from twinguard.web.contracts import (
    EpisodeBundleExport,
    ExperimentExport,
    LibraryExport,
    NetworkExport,
)
from twinguard.web.exporter import (
    DEFAULT_EXPORT_DIR,
    export_network,
)


def test_network_export_validates_and_has_3d_coords() -> None:
    """Exported IEEE 33-bus network validates and assigns unique 3D positions."""
    net = export_network()
    assert len(net.buses) == 33
    assert len(net.lines) == 35
    assert any(line.is_tie for line in net.lines)
    positions = {(b.position.x, b.position.y, b.position.z) for b in net.buses}
    assert len(positions) == 33


def test_exported_library_and_experiments_validate_and_load_via_api() -> None:
    """W0 artifacts validate against Pydantic contracts and serve cleanly from FastAPI."""
    assert (DEFAULT_EXPORT_DIR / "network.json").exists()
    assert (DEFAULT_EXPORT_DIR / "library.json").exists()

    app = create_app(data_dir=DEFAULT_EXPORT_DIR)
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    net = NetworkExport.model_validate(client.get("/api/network").json())
    assert len(net.buses) == 33

    lib = LibraryExport.model_validate(client.get("/api/library").json())
    assert len(lib.episodes) == 30
    first_ep_id = lib.episodes[0].episode_id

    ep_resp = client.get(f"/api/episodes/{first_ep_id}")
    assert ep_resp.status_code == 200
    bundle = EpisodeBundleExport.model_validate(ep_resp.json())
    assert len(bundle.frames.frames) >= 2

    for rq_id in ("rq1", "rq2", "rq3", "rq4", "rq5", "rq6"):
        rq_resp = client.get(f"/api/experiments/{rq_id}")
        assert rq_resp.status_code == 200
        exp = ExperimentExport.model_validate(rq_resp.json())
        assert exp.rq_id == rq_id
        assert len(exp.config_hash) == 64

    doc_resp = client.get("/api/docs/results")
    assert doc_resp.status_code == 200
    assert "TwinGuard Experimental Results" in doc_resp.text

    missing = client.get("/api/episodes/does_not_exist")
    assert missing.status_code == 404


def test_live_run_post_and_websocket_stream(tmp_path: Path) -> None:
    """POST /api/runs starts a worker and WS /ws/runs/{id} streams frames to completion."""
    app = create_app(data_dir=tmp_path)
    client = TestClient(app)

    resp = client.post(
        "/api/runs",
        json={
            "seed": 10002,
            "system_id": "B5",
            "fault_type": "line_fault",
            "fault_level": "none",
            "proposer": "heuristic",
            "mismatch_scale": 1.0,
            "robust_k": 1,
        },
    )
    assert resp.status_code == 202
    payload = resp.json()
    run_id = payload["run_id"]

    messages: list[dict[str, object]] = []
    with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] in ("complete", "error"):
                break

    frame_msgs = [m for m in messages if m["type"] == "frame"]
    assert len(frame_msgs) >= 3
    assert messages[-1]["type"] == "complete"
    assert messages[-1]["result"]["system_id"] == "B5"

    # Completed live run is persisted and retrievable via GET /api/episodes/{id}.
    saved = client.get(f"/api/episodes/{run_id}")
    assert saved.status_code == 200
