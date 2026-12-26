import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from filelock import FileLock

from src.api.routers import chat, document
from src.application.qa import Application
from src.core.config import Settings
from src.infrastructure.library import Missing, Busy


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(server: FastAPI):
        config.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        with FileLock(config.data_dir / "worker.lock", timeout=0):
            core = Application(config)
            server.state.core = core
            task = asyncio.create_task(core.jobs.run())
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                await core.close()

    server = FastAPI(title="Vietnamese Evidence-Grounded RAG", version="1.0.0", lifespan=lifespan)

    @server.exception_handler(Missing)
    async def missing(request: Request, exc: Missing):
        return JSONResponse({"detail": "Tài liệu chưa sẵn sàng hoặc không tồn tại."}, 404)

    @server.exception_handler(Busy)
    async def busy(request: Request, exc: Busy):
        return JSONResponse({"detail": str(exc)}, 409, headers={"Retry-After": "2"})

    @server.middleware("http")
    async def headers(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            max_size = (
                (config.max_upload_mb + 1) * 1024**2
                if request.url.path == "/api/v1/documents"
                else 256 * 1024
            )
            if request.method == "POST" and request.url.path.rstrip("/") in (
                "/api/v1/documents",
                "/api/v1/ask",
            ):
                if (
                    "content-length" not in request.headers
                    or "transfer-encoding" in request.headers
                ):
                    return JSONResponse({"detail": "Cần khai báo kích thước yêu cầu."}, 411)
            length = request.headers.get("content-length", "0")
            if len(length) > 12 or not length.isdecimal() or int(length) > max_size:
                return JSONResponse({"detail": "Yêu cầu quá lớn."}, 413)
        result = await call_next(request)
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            result.headers["Cache-Control"] = "no-store"
        return result

    @server.get("/api/v1/health")
    def health():
        return {"status": "ok", "mode": config.mode, "generator": config.generator}

    server.include_router(document.router, prefix="/api/v1")
    server.include_router(chat.router, prefix="/api/v1")
    if (config.static_dir / "index.html").is_file():
        server.mount("/", StaticFiles(directory=config.static_dir, html=True), name="ui")
    return server


app = create_app()
