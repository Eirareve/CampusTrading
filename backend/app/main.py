import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.cors import configure_cors
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.response import ApiResponse, success_response

settings = get_settings()

configure_logging(settings.log_level)

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
)

register_exception_handlers(app)
configure_cors(app, settings)

static_dir = Path(__file__).resolve().parents[1] / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

app.include_router(
    api_router,
    prefix=settings.api_v1_prefix,
)

logger.info(
    "Application initialized: %s | environment=%s",
    settings.app_name,
    settings.app_env,
)


@app.get("/health", response_model=ApiResponse[dict[str, str]])
def health_check():
    return success_response(data={"status": "ok"})


# 生产环境单容器托管 Vue 打包产物与 SPA 历史路由兜底
frontend_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
index_html = frontend_dist / "index.html"
if index_html.is_file():
    dist_root = frontend_dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        if full_path:
            candidate = (dist_root / full_path).resolve()
            if candidate.is_file() and candidate.is_relative_to(dist_root):
                return FileResponse(candidate)
        return FileResponse(index_html)
