"""Authenticated loopback service started by the desktop supervisor."""

import json
import os
import sqlite3
from pathlib import Path
import secrets
import socket
import sys
import threading

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from .catalogue import Catalogue
from .routes import catalogue_router


def create_app(token: str, catalogue=None) -> FastAPI:
    def authenticate(authorization: str = Header(default="")):
        if not secrets.compare_digest(authorization.encode(), f"Bearer {token}".encode()):
            raise HTTPException(401, "Authentication required")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(authenticate)])

    @app.exception_handler(KeyError)
    async def unknown(request: Request, exc: KeyError):
        return JSONResponse({"detail": "Source registration no longer exists."}, status_code=404)

    @app.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(OSError)
    async def unavailable(request: Request, exc: Exception):
        return JSONResponse({"detail": "Operation failed. Check drive availability, permissions and free space."}, status_code=409)

    if catalogue:
        app.include_router(catalogue_router(catalogue))

    @app.get("/health")
    def health():
        return {"status": "ready", "version": "0.2.3"}

    return app


def main():
    session = json.loads(sys.stdin.buffer.readline(8192))
    token = session["token"]
    if not isinstance(token, str) or len(token) < 32:
        raise ValueError("Invalid desktop session")
    config = os.environ.get("FPM_CONFIG_DIR")
    if config and os.name == "nt":
        # Load native libraries on the main thread before the server starts.
        # Leave model verification and inference on the on-demand worker.
        try:
            import cv2
            from sklearn.cluster import AgglomerativeClustering
        except (ImportError, OSError):
            pass  # Detection reports missing dependencies. Browsing stays available.
    catalogue = Catalogue(Path(os.environ["FPM_INSTALL_DIR"]), Path(config)) if config else None
    if catalogue:
        catalogue.indexer.start()
    server = uvicorn.Server(uvicorn.Config(create_app(token, catalogue), host="127.0.0.1",
                            access_log=False, log_level="warning", proxy_headers=False))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", 0))
        listener.listen()

        def watch_parent():
            sys.stdin.buffer.read()
            server.should_exit = True

        threading.Thread(target=watch_parent, daemon=True).start()
        print(listener.getsockname()[1], flush=True)
        try:
            server.run(sockets=[listener])
        finally:
            if catalogue:
                catalogue.close()


if __name__ == "__main__":
    main()
