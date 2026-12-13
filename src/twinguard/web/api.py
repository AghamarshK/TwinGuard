"""FastAPI backend API serving exported TwinGuard artifacts and live WebSocket runs."""

import asyncio
import json
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from twinguard.schemas import EpisodeResult
from twinguard.web.contracts import (
    EpisodeBundleExport,
    EpisodeFramesExport,
    FrameSnapshot,
    LiveRunRequest,
)
from twinguard.web.exporter import DEFAULT_EXPORT_DIR, REPO_ROOT, run_and_record_episode

DOC_ALLOWLIST: dict[str, Path] = {
    "readme": REPO_ROOT / "README.md",
    "results": REPO_ROOT / "docs" / "RESULTS.md",
    "phase_log": REPO_ROOT / "docs" / "PHASE_LOG.md",
    "decisions": REPO_ROOT / "docs" / "DECISIONS.md",
    "topologies": REPO_ROOT / "tests" / "topologies.md",
}


@dataclass
class _RunRecord:
    run_id: str
    request: LiveRunRequest
    status: str = "running"
    frames: list[FrameSnapshot] = field(default_factory=list)
    result: EpisodeResult | None = None
    trace: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    done_event: threading.Event = field(default_factory=threading.Event)


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"Artifact not found: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _start_live_run_worker(record: _RunRecord, data_dir: Path) -> None:
    def _worker() -> None:
        try:

            def _on_frame(frame: FrameSnapshot) -> None:
                record.frames.append(frame)

            res, frames_exp, trace_events = run_and_record_episode(
                record.request,
                episode_id=record.run_id,
                on_frame=_on_frame,
            )
            record.result = res
            record.trace = [e.model_dump(mode="json") for e in trace_events]
            record.status = "completed"

            # Save completed live run so GET /api/episodes/{id} can also inspect it.
            ep_dir = data_dir / "episodes" / record.run_id
            ep_dir.mkdir(parents=True, exist_ok=True)
            (ep_dir / "result.json").write_text(res.model_dump_json(indent=2), encoding="utf-8")
            (ep_dir / "frames.json").write_text(frames_exp.model_dump_json(), encoding="utf-8")
            trace_lines = [e.model_dump_json() for e in trace_events]
            (ep_dir / "trace.jsonl").write_text(
                "\n".join(trace_lines) + ("\n" if trace_lines else ""), encoding="utf-8"
            )
        except Exception as exc:  # pragma: no cover - surfaced to client cleanly
            record.error = str(exc)
            record.status = "failed"
        finally:
            record.done_event.set()

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()


def create_app(data_dir: Path | None = None) -> FastAPI:
    """Create and configure the TwinGuard FastAPI application."""
    resolved_data = (data_dir or DEFAULT_EXPORT_DIR).resolve()
    app = FastAPI(title="TwinGuard Web Demo API", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    runs: dict[str, _RunRecord] = {}

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "label": "simulation, quasi-static plant"}

    @app.get("/api/network")
    def get_network() -> dict[str, Any]:
        return _load_json(resolved_data / "network.json")

    @app.get("/api/library")
    def get_library() -> dict[str, Any]:
        return _load_json(resolved_data / "library.json")

    @app.get("/api/episodes/{episode_id}")
    def get_episode(episode_id: str) -> dict[str, Any]:
        ep_dir = resolved_data / "episodes" / episode_id
        if not ep_dir.exists():
            raise HTTPException(status_code=404, detail=f"Episode {episode_id!r} not found.")
        result = EpisodeResult.model_validate(_load_json(ep_dir / "result.json"))
        frames = EpisodeFramesExport.model_validate(_load_json(ep_dir / "frames.json"))
        trace = _load_jsonl(ep_dir / "trace.jsonl")
        bundle = EpisodeBundleExport(result=result, frames=frames, trace=trace)
        return bundle.model_dump(mode="json")

    @app.get("/api/experiments/{rq_id}")
    def get_experiment(rq_id: str) -> dict[str, Any]:
        clean = rq_id.lower()
        return _load_json(resolved_data / "experiments" / f"{clean}.json")

    @app.get("/api/docs/{name}", response_class=PlainTextResponse)
    def get_doc(name: str) -> str:
        key = name.lower()
        if key not in DOC_ALLOWLIST:
            raise HTTPException(status_code=404, detail=f"Unknown document: {name!r}")
        path = DOC_ALLOWLIST[key]
        if not path.exists():
            raise HTTPException(status_code=404, detail=f"Document missing: {path.name}")
        return path.read_text(encoding="utf-8")

    @app.post("/api/runs", status_code=202)
    def start_run(request: LiveRunRequest) -> dict[str, str]:
        run_id = f"live_{request.system_id}_{uuid.uuid4().hex[:8]}"
        record = _RunRecord(run_id=run_id, request=request)
        runs[run_id] = record
        _start_live_run_worker(record, resolved_data)
        return {"run_id": run_id, "status": "running", "ws_url": f"/ws/runs/{run_id}"}

    @app.websocket("/ws/runs/{run_id}")
    async def stream_run(websocket: WebSocket, run_id: str) -> None:
        await websocket.accept()
        record = runs.get(run_id)
        if record is None:
            await websocket.send_json({"type": "error", "error": f"Unknown run_id: {run_id}"})
            await websocket.close(code=1008)
            return

        sent_index = 0
        try:
            while True:
                while sent_index < len(record.frames):
                    frame = record.frames[sent_index]
                    await websocket.send_json(
                        {"type": "frame", "frame": frame.model_dump(mode="json")}
                    )
                    sent_index += 1
                if record.done_event.is_set() and sent_index >= len(record.frames):
                    if record.status == "completed" and record.result is not None:
                        await websocket.send_json(
                            {
                                "type": "complete",
                                "run_id": run_id,
                                "result": record.result.model_dump(mode="json"),
                                "trace": record.trace,
                            }
                        )
                    else:
                        await websocket.send_json(
                            {"type": "error", "run_id": run_id, "error": record.error or "failed"}
                        )
                    break
                await asyncio.sleep(0.05)
        except WebSocketDisconnect:
            return
        await websocket.close()

    # Serve compiled static frontend if web/dist exists (for live Docker/local mode).
    dist_dir = REPO_ROOT / "web" / "dist"
    if dist_dir.exists():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="static")

    return app


app = create_app()
