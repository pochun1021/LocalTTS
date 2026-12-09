"""Service API and the legacy local Web workflow on one worker."""

from __future__ import annotations

import argparse
import base64
import binascii
import ipaddress
import json
import re
import sqlite3
import ssl
import tempfile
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
from .ui_store import StoreWorkflow
from .web import MAX_INPUT_BYTES, MAX_TIMELINE_MS, STATIC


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


def create_app(store: JobStore | None = None, keys: ApiKeys | None = None, *,
               enable_ui: bool = False, remote: bool = False) -> FastAPI:
    if keys is not None and store is None:
        raise ValueError("API keys require a JobStore")
    if enable_ui and store is None:
        raise ValueError("Web UI requires a JobStore")
    if enable_ui and store.limits.retain_seconds < 3600:
        raise ValueError("Web UI requires at least 3600 seconds of result retention")
    if remote and keys is None:
        raise ValueError("remote mode requires API keys")
    app = FastAPI(
        title="LocalTTS Service API",
        version="1.0.0",
        description="LocalTTS Service API; Job routes require configured client keys and store.",
        docs_url=None,
        redoc_url=None,
    )
    @app.get("/swagger-ui/{asset}", include_in_schema=False)
    def swagger_asset(asset: str):
        if asset not in PUBLIC_SWAGGER_ASSETS:
            raise HTTPException(status_code=404)
        return FileResponse(SWAGGER_ASSETS / asset)

    def docs_owner(request: Request) -> bool:
        header = request.headers.get("authorization", "")
        if not header.startswith("Basic ") or keys is None:
            return False
        try:
            raw = base64.b64decode(header[6:], validate=True).decode("ascii")
            client, secret = raw.split(":", 1)
        except (ValueError, UnicodeError, binascii.Error):
            return False
        return keys.owner("Bearer " + secret) == client

    @app.middleware("http")
    async def access_boundary(request: Request, call_next):
        match = UNSUPPORTED_VERSION.match(request.url.path)
        if match and match.group(1) != "1":
            return JSONResponse(
                status_code=404,
                content={"error": {"code": "unsupported_api_version", "message": "Unsupported API version"}},
            )
        if remote and (request.url.path in {"/docs", "/openapi.json"} or
                       request.url.path.startswith("/swagger-ui/")) and not docs_owner(request):
            return Response(b"Unauthorized", status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="LocalTTS docs"',
                                     "Cache-Control": "no-store"}, media_type="text/plain")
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

    if store is not None:
        @app.on_event("startup")
        def start_store() -> None:
            store.start()

        @app.on_event("shutdown")
        def close_store() -> None:
            store.close()

    if enable_ui and store is not None:
        workflow = StoreWorkflow(store)

        def ui_response(status: int, body: bytes, content_type: str) -> Response:
            return Response(body, status_code=status, headers={
                "Content-Type": content_type,
                "Content-Length": str(len(body)),
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'",
            })

        def allowed_ui(request: Request) -> bool:
            try:
                peer = ipaddress.ip_address(request.client.host if request.client else "")
            except ValueError:
                return False
            if not peer.is_loopback:
                return False
            port = request.scope.get("server", (None, None))[1]
            return request.headers.get("host", "") in {"127.0.0.1", f"127.0.0.1:{port}"}

        @app.get("/", include_in_schema=False)
        def ui_index(request: Request):
            if not allowed_ui(request):
                return ui_response(403, b"Forbidden", "text/plain")
            page = (STATIC / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", workflow.token)
            return ui_response(200, page.encode(), "text/html; charset=utf-8")

        @app.get("/app.js", include_in_schema=False)
        @app.get("/style.css", include_in_schema=False)
        def ui_asset(request: Request):
            if not allowed_ui(request):
                return ui_response(403, b"Forbidden", "text/plain")
            path = request.url.path.lstrip("/")
            mime = "text/javascript" if path.endswith(".js") else "text/css"
            return ui_response(200, (STATIC / path).read_bytes(), mime)

        @app.get("/favicon.ico", include_in_schema=False)
        def ui_favicon(request: Request):
            if not allowed_ui(request):
                return ui_response(403, b"Forbidden", "text/plain")
            return ui_response(204, b"", "image/x-icon")

        @app.get("/status", include_in_schema=False)
        def ui_status(request: Request):
            if not allowed_ui(request):
                return ui_response(403, b"Forbidden", "text/plain")
            return ui_response(200, json.dumps(workflow.snapshot(), ensure_ascii=False).encode(),
                               "application/json; charset=utf-8")

        @app.get("/download", include_in_schema=False)
        def ui_download(request: Request):
            if not allowed_ui(request):
                return ui_response(403, b"Forbidden", "text/plain")
            wav = workflow.download()
            return ui_response(200, wav, "audio/wav") if wav is not None else ui_response(404, b"No completed WAV", "text/plain")

        @app.post("/jobs", include_in_schema=False)
        async def ui_submit(request: Request):
            if not allowed_ui(request) or request.headers.get("x-localtts-token") != workflow.token:
                return ui_response(403, b"Forbidden", "text/plain")
            if request.headers.get("content-type") != "application/octet-stream":
                return ui_response(404, b"Not found", "text/plain")
            try:
                length = int(request.headers.get("content-length", "-1"))
                if length < 0 or length > MAX_INPUT_BYTES:
                    raise InputError("SRT 為空或超過 1 MiB 上限")
                data = bytearray()
                async for chunk in request.stream():
                    if len(data) + len(chunk) > MAX_INPUT_BYTES:
                        raise InputError("SRT 超過 1 MiB 上限")
                    data.extend(chunk)
                if len(data) != length:
                    raise InputError("SRT 長度不符")
                workflow.start(bytes(data))
                return ui_response(202, b'{"state":"running"}', "application/json")
            except (InputError, RuntimeError, ValueError) as exc:
                status = 409 if isinstance(exc, RuntimeError) else 400
                return ui_response(status, json.dumps({"error": str(exc)}, ensure_ascii=False).encode(),
                                   "application/json; charset=utf-8")

    if store is not None and keys is not None:
        bearer_scheme = HTTPBearer(auto_error=False)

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


def serve_local_ui(assets: Path, device: str, port: int) -> None:
    """Run the legacy UI with the same persistent worker used by v1 jobs."""
    import uvicorn

    with tempfile.TemporaryDirectory(prefix="localtts-ui-") as directory:
        limits = JobLimits(max_active=1, max_input_bytes=MAX_INPUT_BYTES,
                           max_disk_bytes=64 * 1024 * 1024, queue_seconds=900,
                           run_seconds=3600, retain_seconds=3600, tombstone_seconds=3600)
        engine = ServiceEngine(assets, device)
        store = JobStore(Path(directory), limits, engine)
        engine.store = store
        print(f"LocalTTS: http://127.0.0.1:{port}/", flush=True)
        uvicorn.run(create_app(store, enable_ui=True), host="127.0.0.1", port=port,
                    proxy_headers=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Service API")
    parser.add_argument("--port", type=int, required=True, help="TCP port (1024-65535)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--enable-remote", action="store_true")
    parser.add_argument("--certfile", type=Path)
    parser.add_argument("--keyfile", type=Path)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--keys-file", type=Path)
    parser.add_argument("--limits-json", type=Path)
    parser.add_argument("--assets", type=Path, default=Path("models/breezyvoice-p0b2"))
    parser.add_argument("--device", choices=("auto", "cuda:0", "cpu"), default="auto")
    parser.add_argument("--experimental-candidate", action="store_true")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")
    try:
        loopback_host = ipaddress.ip_address(args.host).is_loopback
    except ValueError:
        parser.error("--host must be an IP address")
    if not loopback_host and not args.enable_remote:
        parser.error("non-loopback host requires --enable-remote")

    configured = (args.data_dir, args.keys_file, args.limits_json)
    if any(configured) and (not all(configured) or not args.experimental_candidate):
        parser.error("Job API requires --data-dir, --keys-file, --limits-json and --experimental-candidate")
    if args.enable_remote:
        if not all(configured) or not args.certfile or not args.keyfile:
            parser.error("remote mode requires Job API credentials, TLS certificate and private key")
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(str(args.certfile), str(args.keyfile))
        except (OSError, ssl.SSLError) as exc:
            parser.error(f"invalid TLS certificate or private key: {exc}")
    elif args.certfile or args.keyfile:
        parser.error("TLS certificate and private key require --enable-remote")

    store = keys = None
    if all(configured):
        keys = ApiKeys.load(args.keys_file)
        limits = JobLimits(**json.loads(args.limits_json.read_text(encoding="utf-8")))
        engine = ServiceEngine(args.assets, args.device)
        store = JobStore(args.data_dir, limits, engine)
        engine.store = store

    import uvicorn

    uvicorn.run(create_app(store, keys, enable_ui=store is not None, remote=args.enable_remote),
                host=args.host, port=args.port, proxy_headers=False,
                ssl_certfile=str(args.certfile) if args.enable_remote else None,
                ssl_keyfile=str(args.keyfile) if args.enable_remote else None)


if __name__ == "__main__":
    main()
