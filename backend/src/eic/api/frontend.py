"""frontend 领域；通过显式装配提供跨域依赖。"""
import os
from collections.abc import Callable
from dataclasses import dataclass
from os import PathLike
from pathlib import Path
from types import SimpleNamespace as _RouteExports
from typing import Any

from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from starlette.types import Scope

from eic.api.runtime import RuntimeBindings


def frontend_media_type(path: str | PathLike[str]) -> str | None:
    """固定模块脚本和样式表的媒体类型，避免 Windows 注册表覆盖。"""
    suffix = Path(path).suffix.lower()
    if suffix in {".js", ".mjs"}:
        return "text/javascript"
    if suffix == ".css":
        return "text/css"
    return None


class FrontendStaticFiles(StaticFiles):
    """保持静态文件的条件请求行为，并固定前端资源的媒体类型。"""

    def file_response(
        self, full_path: str | PathLike[str], stat_result: os.stat_result, scope: Scope, status_code: int = 200
    ) -> Response:
        response = super().file_response(full_path, stat_result, scope, status_code)
        media_type = frontend_media_type(full_path)
        if media_type is not None and response.status_code != 304:
            response.headers["content-type"] = f"{media_type}; charset=utf-8"
        return response


@dataclass(frozen=True)
class Dependencies:
    FileResponse: Callable[..., Any]


def bind_routes(app, *, dependencies: Dependencies, runtime: RuntimeBindings):
    def mount_frontend() -> None:
        if not runtime.settings.serve_frontend:
            return
        dist = runtime.settings.frontend_dist_path()
        assets = dist / "assets"
        index_file = dist / "index.html"
        if not index_file.is_file():
            return
        if assets.is_dir():
            app.mount("/assets", FrontendStaticFiles(directory=assets), name="frontend-assets")

        @app.get("/{full_path:path}")
        async def spa_fallback(full_path: str):
            if full_path.startswith("api/") or full_path in {"health", "docs", "redoc", "openapi.json"}:
                raise HTTPException(status_code=404, detail={"code": 404, "errMsg": "接口不存在"})
            candidate = (dist / full_path).resolve()
            try:
                candidate.relative_to(dist.resolve())
            except ValueError:
                raise HTTPException(status_code=404, detail={"code": 404, "errMsg": "文件不存在"})
            if full_path and candidate.is_file():
                return dependencies.FileResponse(candidate, media_type=frontend_media_type(candidate))
            return dependencies.FileResponse(index_file)

    return _RouteExports(
        mount_frontend=mount_frontend,
    )
