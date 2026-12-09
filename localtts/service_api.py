"""Loopback service API; the existing Web workflow remains separate."""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Security
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.security import HTTPBearer
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel

from .api_keys import ApiKeys
from .core import InputError, parse_srt
from .job_store import CapacityError, JobLimits, JobStore
from .service_runtime import ServiceEngine
from .web import MAX_INPUT_BYTES, MAX_TIMELINE_MS


SWAGGER_ASSETS = Path(__file__).parent / "static" / "swagger-ui"
PUBLIC_SWAGGER_ASSETS = frozenset({"swagger-ui-bundle.js", "swagger-ui.css", "favicon-32x32.png"})
UNSUPPORTED_VERSION = re.compile(r"^/v(\d+)(?:/|$)")


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    api_version: Literal["v1"] = "v1"


class AcceptedJob(BaseModel):
    id: str
    state: Literal["queued"]
    status_url: str


class JobStatus(BaseModel):
    id: str
    kind: Literal["text", "srt"]
    state: str
    created: float
    updated: float
    progress: float
    error: str | None
    requested_device: str | None
    actual_device: str | None
    components: dict
    device_events: list[dict]
    report: dict | None


class CancelResult(BaseModel):
    status: int


JOB_ERRORS = {401: {"description": "Invalid API key"},
              404: {"description": "Unknown or unowned Job"},
              409: {"description": "Invalid state"},
              410: {"description": "Expired Job"},
              413: {"description": "Input too large"},
              422: {"description": "Invalid input"},
              429: {"description": "Capacity full"},
              503: {"description": "Storage unavailable"}}


def _public_job(row: dict) -> dict:
    device = json.loads(row["device_json"]) if row.get("device_json") else {}
    events = []
    for event in device.get("device_events", []):
        public = {key: value for key, value in event.items()
                  if key in {"event", "from", "to", "phase", "quality_impact"}}
        if event.get("event") == "fallback":
            public["reason"] = "unsupported_cuda_operator"
        events.append(public)
    report = json.loads(row["report_json"]) if row.get("report_json") else None
    if report:
        report = {"processed": report.get("processed"), "total": report.get("total"),
                  "overflow_count": report.get("overflow_count"), "overflows": report.get("overflows", []),
                  "errors": [{"number": item.get("number"), "reason": "inference_error"}
                             for item in report.get("errors", [])]}
    return {"id": row["id"], "kind": row["kind"], "state": row["state"],
            "created": row["created"], "updated": row["updated"],
            "progress": row["progress"], "error": row["error"],
            "requested_device": device.get("requested_device"),
            "actual_device": device.get("actual_device"),
            "components": device.get("components", {}), "device_events": events,
            "report": report}


def create_app(store: JobStore | None = None, keys: ApiKeys | None = None) -> FastAPI:
    if (store is None) != (keys is None):
        raise ValueError("JobStore and API keys must be configured together")
    app = FastAPI(
        title="LocalTTS Service API",
        version="1.0.0",
        description="LocalTTS loopback API; Job routes require configured client keys and store.",
        docs_url=None,
        redoc_url=None,
    )
    @app.get("/swagger-ui/{asset}", include_in_schema=False)
    def swagger_asset(asset: str):
        if asset not in PUBLIC_SWAGGER_ASSETS:
            raise HTTPException(status_code=404)
        return FileResponse(SWAGGER_ASSETS / asset)

    @app.middleware("http")
    async def reject_unsupported_version(request: Request, call_next):
        match = UNSUPPORTED_VERSION.match(request.url.path)
        if match and match.group(1) != "1":
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "unsupported_api_version", "message": "Unsupported API version"}},
            )
        return await call_next(request)

    @app.get("/v1/health", response_model=Health, summary="Check API process health")
    def health() -> Health:
        return Health()

    @app.get("/docs", include_in_schema=False)
    def swagger_ui():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url,
            title="LocalTTS Service API - Swagger UI",
            swagger_js_url="/swagger-ui/swagger-ui-bundle.js",
            swagger_css_url="/swagger-ui/swagger-ui.css",
            swagger_favicon_url="/swagger-ui/favicon-32x32.png",
        )

    if store is not None and keys is not None:
        bearer_scheme = HTTPBearer(auto_error=False)
        @app.on_event("startup")
        def start_store() -> None:
            store.start()

        @app.on_event("shutdown")
        def close_store() -> None:
            store.close()

        def owner(request: Request) -> str:
            client = keys.owner(request.headers.get("authorization", ""))
            if client is None:
                raise HTTPException(status_code=401, detail="invalid_api_key",
                                    headers={"WWW-Authenticate": "Bearer"})
            return client

        def lookup(client: str, job_id: str) -> dict:
            status, row = store.lookup(client, job_id)
            if status != 200:
                raise HTTPException(status_code=status, detail="job_expired" if status == 410 else "job_not_found")
            return row

        async def bounded_body(request: Request) -> bytes:
            data = bytearray()
            async for chunk in request.stream():
                if len(data) + len(chunk) > store.limits.max_input_bytes:
                    raise HTTPException(status_code=413, detail="input_limit")
                data.extend(chunk)
            return bytes(data)

        def submit(client: str, kind: str, data: bytes) -> JSONResponse:
            try:
                job_id = store.submit(client, kind, data, requested_device=getattr(store.engine, "device", "auto"))
            except CapacityError as exc:
                raise HTTPException(status_code=429, detail=str(exc)) from exc
            except (OSError, sqlite3.Error) as exc:
                raise HTTPException(status_code=503, detail="storage_unavailable") from exc
            body = {"id": job_id, "state": "queued", "status_url": f"/v1/jobs/{job_id}"}
            return JSONResponse(status_code=202, content=body,
                                headers={"Location": body["status_url"]})

        @app.post("/v1/jobs/text", status_code=202, response_model=AcceptedJob,
                  responses=JOB_ERRORS, tags=["jobs"], dependencies=[Security(bearer_scheme)],
                  openapi_extra={"requestBody": {"required": True, "content": {"application/json": {
                      "schema": {"type": "object", "properties": {"text": {"type": "string"}},
                                 "required": ["text"]}}}}})
        async def submit_text(request: Request):
            client = owner(request)
            if request.headers.get("content-type", "").split(";", 1)[0] != "application/json":
                raise HTTPException(status_code=415, detail="unsupported_media_type")
            try:
                body = json.loads(await bounded_body(request))
            except (ValueError, UnicodeError) as exc:
                raise HTTPException(status_code=422, detail="invalid_text") from exc
            if not isinstance(body, dict) or not isinstance(body.get("text"), str):
                raise HTTPException(status_code=422, detail="invalid_text")
            text = body["text"].strip()
            if not text or any(ord(ch) < 32 and ch not in "\n\t" for ch in text):
                raise HTTPException(status_code=422, detail="invalid_text")
            data = text.encode("utf-8")
            if len(data) > store.limits.max_input_bytes:
                raise HTTPException(status_code=413, detail="input_limit")
            return submit(client, "text", data)

        @app.post("/v1/jobs/srt", status_code=202, response_model=AcceptedJob,
                  responses=JOB_ERRORS, tags=["jobs"], dependencies=[Security(bearer_scheme)])
        async def submit_srt(request: Request):
            client = owner(request)
            if request.headers.get("content-type", "").split(";", 1)[0] not in {"application/x-subrip", "text/plain"}:
                raise HTTPException(status_code=415, detail="unsupported_media_type")
            data = await bounded_body(request)
            if len(data) > MAX_INPUT_BYTES:
                raise HTTPException(status_code=413, detail="input_limit")
            try:
                cues = parse_srt(data)
            except (InputError, ValueError, UnicodeError) as exc:
                raise HTTPException(status_code=422, detail="invalid_srt") from exc
            if cues[-1].end_ms > MAX_TIMELINE_MS:
                raise HTTPException(status_code=422, detail="timeline_limit")
            return submit(client, "srt", data)

        @app.get("/v1/jobs/{job_id}", response_model=JobStatus,
                 responses=JOB_ERRORS, tags=["jobs"], dependencies=[Security(bearer_scheme)])
        def job_status(job_id: str, request: Request):
            return _public_job(lookup(owner(request), job_id))

        @app.get("/v1/jobs/{job_id}/audio", responses=JOB_ERRORS,
                 tags=["jobs"], dependencies=[Security(bearer_scheme)])
        def job_audio(job_id: str, request: Request):
            client = owner(request)
            row = lookup(client, job_id)
            if row["state"] != "done":
                raise HTTPException(status_code=409, detail="job_not_done")
            wav = store.audio(client, job_id)
            if wav is None:
                raise HTTPException(status_code=409, detail="audio_unavailable")
            return Response(wav, media_type="audio/wav", headers={"Content-Disposition": f'attachment; filename="{job_id}.wav"'})

        @app.post("/v1/jobs/{job_id}/cancel", response_model=CancelResult,
                  responses=JOB_ERRORS, tags=["jobs"], dependencies=[Security(bearer_scheme)])
        def cancel_job(job_id: str, request: Request):
            status = store.cancel(owner(request), job_id)
            return JSONResponse(status_code=status, content={"status": status})

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local API on localhost")
    parser.add_argument("--port", type=int, required=True, help="explicit local TCP port (1024-65535)")
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--keys-file", type=Path)
    parser.add_argument("--limits-json", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("models/breezyvoice-p0b2"))
    parser.add_argument("--device", choices=("auto", "cuda:0", "cpu"), default="auto")
    parser.add_argument("--experimental-candidate", action="store_true")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")

    configured = (args.data_dir, args.keys_file, args.limits_json)
    if any(configured) and (not all(configured) or not args.experimental_candidate):
        parser.error("Job API requires --data-dir, --keys-file, --limits-json and --experimental-candidate")

    store = keys = None
    if all(configured):
        keys = ApiKeys.load(args.keys_file)
        limits = JobLimits(**json.loads(args.limits_json.read_text(encoding="utf-8")))
        engine = ServiceEngine(args.assets, args.device)
        store = JobStore(args.data_dir, limits, engine)
        engine.store = store

    import uvicorn

    uvicorn.run(create_app(store, keys), host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
