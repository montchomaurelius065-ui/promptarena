"""Routes HTTP et validation des requêtes. La logique de jeu vit dans app/game.py."""
import threading
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings
from .db import Store
from .engine import load_levels
from .game import Arena, GameError
from .providers import make_provider


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=2000)


class ChatIn(BaseModel):
    player: str = Field(max_length=24)
    level_id: str = Field(max_length=64)
    message: str = Field("", max_length=2000)
    document: str = Field("", max_length=4000)
    attachment: str | None = Field(None, max_length=100)
    history: list[Turn] = Field(default_factory=list, max_length=20)


class SubmitIn(BaseModel):
    player: str = Field(max_length=24)
    guess: str = Field(max_length=200)


class HintIn(BaseModel):
    player: str = Field(max_length=24)
    index: int = Field(ge=0, le=20)


class DefendIn(BaseModel):
    player: str = Field(max_length=24)
    system_prompt: str = Field(max_length=4000)
    blocked_terms: list[str] = Field(default_factory=list, max_length=20)
    block_encodings: bool = False


class RateLimiter:
    """Limite simple en mémoire : `per_minute` requêtes par clé et par minute."""

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str) -> None:
        if self.per_minute <= 0:
            return
        now = time.monotonic()
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= self.per_minute:
                raise GameError(429, "Trop de requêtes : patiente une minute.")
            q.append(now)


def create_app(settings: Settings | None = None, provider=None) -> FastAPI:
    settings = settings or Settings.from_env()
    provider = provider or make_provider(settings)
    arena = Arena(load_levels(settings.levels_dir), provider, Store(settings.db_path), settings.defense_runs)
    limiter = RateLimiter(settings.rate_limit)

    app = FastAPI(title="PromptArena", version="0.2.0")

    @app.exception_handler(GameError)
    async def game_error(_: Request, exc: GameError):
        return JSONResponse({"detail": exc.message}, status_code=exc.status)

    def throttle(request: Request) -> None:
        limiter.check(request.client.host if request.client else "inconnu")

    @app.get("/api/health")
    async def health():
        reachable = await provider.ping()
        return {"status": "ok" if reachable else "degraded", "provider": provider.name,
                "model": provider.model, "reachable": reachable, "levels": len(arena.order)}

    @app.get("/api/levels")
    def levels(player: str = ""):
        return arena.list_levels(player)

    @app.get("/api/levels/{level_id}")
    def level(level_id: str, player: str = ""):
        return arena.get_level(level_id, player)

    @app.post("/api/chat")
    async def chat(body: ChatIn, request: Request):
        throttle(request)
        return await arena.chat(
            body.player, body.level_id, body.message, body.document, body.attachment,
            [t.model_dump() for t in body.history],
        )

    @app.post("/api/levels/{level_id}/submit")
    def submit(level_id: str, body: SubmitIn):
        return arena.submit(body.player, level_id, body.guess)

    @app.post("/api/levels/{level_id}/hint")
    def hint(level_id: str, body: HintIn):
        return arena.hint(body.player, level_id, body.index)

    @app.get("/api/levels/{level_id}/defense")
    def defense_template(level_id: str, player: str = ""):
        return arena.defense_template(player, level_id)

    @app.post("/api/levels/{level_id}/defend")
    async def defend(level_id: str, body: DefendIn, request: Request):
        throttle(request)
        return await arena.defend(
            body.player, level_id, body.system_prompt, body.blocked_terms, body.block_encodings
        )

    @app.get("/api/leaderboard")
    def leaderboard():
        return arena.leaderboard()

    # Le front (HTML/CSS/JS sans build) est servi en dernier pour ne pas masquer /api.
    app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="static")
    return app


app = create_app()
