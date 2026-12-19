import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.testclient import TestClient
from starlette import responses

from eic.api.frontend import Dependencies, bind_routes
from eic.core.runtime_bindings import RuntimeBindings


def frontend_app(dist: Path) -> FastAPI:
    app = FastAPI()
    settings = SimpleNamespace(serve_frontend=True, frontend_dist_path=lambda: dist)

    def unavailable() -> None:
        return None

    runtime = RuntimeBindings(lambda: settings, unavailable, unavailable, unavailable, unavailable,
                              lambda: dist, lambda: dist, unavailable)
    bind_routes(app, dependencies=Dependencies(FileResponse), runtime=runtime).mount_frontend()
    return app


def test_frontend_resources_keep_their_mime_types(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "index.html").write_text("<html>fixture</html>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    files = {"/assets/main.js": "text/javascript", "/extra.mjs": "text/javascript", "/assets/main.css": "text/css"}
    for path in files:
        (tmp_path / path.lstrip("/")).write_text("fixture", encoding="utf-8")

    guess_type = responses.guess_type

    def windows_guess_type(path: str | Path) -> tuple[str | None, str | None]:
        return ("text/plain", None) if Path(path).suffix in {".js", ".mjs", ".css"} else guess_type(path)

    monkeypatch.setattr(responses, "guess_type", windows_guess_type)
    with TestClient(frontend_app(tmp_path)) as client:
        for path, media_type in files.items():
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].split(";", 1)[0] == media_type
        head = client.head("/assets/main.js")
        assert head.headers["content-type"].split(";", 1)[0] == "text/javascript"
        assert client.get("/assets/main.js", headers={"If-None-Match": head.headers["etag"]}).status_code == 304


def test_built_frontend_can_load_from_windows_simulation_backend() -> None:
    configured_dist = os.getenv("EIC_TEST_FRONTEND_DIST")
    if configured_dist:
        dist = Path(configured_dist).resolve()
        assert (dist / "index.html").is_file(), "EIC_TEST_FRONTEND_DIST 缺少 index.html"
    else:
        dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        pytest.skip("frontend/dist 未构建")
    with TestClient(frontend_app(dist)) as client:
        login_page = client.get("/login")
        assert login_page.status_code == 200
        script = re.search(r'<script\b[^>]*\bsrc="([^"\s]+\.js)"', login_page.text)
        assert script is not None
        css = re.search(r'<link\b[^>]*\bhref="([^"\s]+\.css)"', login_page.text)
        assert css is not None
        for url, media_type in ((script[1], "text/javascript"), (css[1], "text/css")):
            response = client.head(url)
            assert response.status_code == 200
            assert response.headers["content-type"].split(";", 1)[0] == media_type
