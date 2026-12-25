"""Serves the built website (frontend/dist), if there is one."""

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import PROJECT_ROOT


FOLDER = PROJECT_ROOT / "frontend/dist"
# The browser may only load the website's own files and use its own API.
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


def add_website(app: FastAPI, folder=FOLDER) -> None:
    """Call this last: the website answers every address left over."""
    if not (folder / "index.html").exists():
        return
    app.mount("/assets", StaticFiles(directory=folder / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Not found.")
        # The website itself reads the address and shows the right page.
        return FileResponse(folder / "index.html", headers=HEADERS)
