"""FastAPI app entrypoint for the StreamMind feature."""

from contextlib import asynccontextmanager
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi import FastAPI

from StreamMind.controller.controller import GroqController
from StreamMind.router.router import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.groq_controller = GroqController()
    yield


app = FastAPI(title="StreamMind API", lifespan=lifespan)
app.include_router(router)
