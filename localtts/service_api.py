"""Phase A service API shell; the existing Web workflow remains separate."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel


SWAGGER_ASSETS = Path(__file__).parent / "static" / "swagger-ui"
PUBLIC_SWAGGER_ASSETS = frozenset({"swagger-ui-bundle.js", "swagger-ui.css", "favicon-32x32.png"})
UNSUPPORTED_VERSION = re.compile(r"^/v(\d+)(?:/|$)")


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    api_version: Literal["v1"] = "v1"


def create_app() -> FastAPI:
    app = FastAPI(
        title="LocalTTS Service API",
        version="1.0.0",
        description="Phase A API process health only; no Job or inference endpoint is available.",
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

    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Phase A API shell on localhost")
    parser.add_argument("--port", type=int, required=True, help="explicit local TCP port (1024-65535)")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("--port must be between 1024 and 65535")

    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
