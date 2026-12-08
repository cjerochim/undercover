"""The UnderCover backend: the app, its health check and the routers."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend import claims, db, records, runs
from backend.seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
    """Seed the database the first time the backend starts."""
    if not db.path().exists():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")


@api.get("/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


api.include_router(claims.router)
api.include_router(records.router)
api.include_router(runs.router)
app.include_router(api)
