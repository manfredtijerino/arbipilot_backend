"""Server setup: host, port, the FastAPI app, and the startup report.

`server.py` calls these in order. Nothing here prints; the report only builds
the status lines, so every line is true by the time it is shown.
"""

import logging
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from api.errors import register_error_handlers
from api.router import API_PREFIX, api_router
from api.routes.trading import dev_router as dev_trading_router
from config.database import dispose_engine, get_engine, session_factory
from config.decisions import Decisions, load_decisions
from config.settings import Settings
from config.version import APP_VERSION
from database.repositories.store import Store
from services import clock
from services.integration_service import CheckResult, CheckThrottle, ReadinessCache
from services.market_service import MarketData
from services.paper_service import PaperTrading
from trading.risk import RiskEngine

logger = logging.getLogger(__name__)

OK = "✔"
FAILED = "✖"

# Production only: after a failed start the app waits and tries again by
# itself. The wait doubles each time and stops growing at five minutes.
RETRY_FIRST_SECONDS = 5
RETRY_LONGEST_SECONDS = 300


def retry_wait_seconds(failed_tries: int) -> int:
    """Seconds to wait after this many failed tries in a row: 5, 10, 20 ... 300."""
    doublings = min(max(failed_tries, 1) - 1, 20)
    return min(RETRY_FIRST_SECONDS * 2**doublings, RETRY_LONGEST_SECONDS)


def _outage_length(failed_tries: int, seconds: float) -> str:
    """For the owner's message: "3 failed tries, about 2 minutes"."""
    tries = "1 failed try" if failed_tries == 1 else f"{failed_tries} failed tries"
    minutes = round(seconds / 60)
    if minutes < 1:
        return f"{tries}, under a minute"
    return f"{tries}, about {minutes} minute{'s' if minutes != 1 else ''}"


def server_host(settings: Settings) -> str:
    """Development listens on the laptop only. The container listens on all of
    its own addresses; Docker decides what the outside can reach."""
    return "0.0.0.0" if settings.is_production else "127.0.0.1"  # noqa: S104


def bind_port(settings: Settings) -> socket.socket:
    """Open the port and start accepting connections. Raises OSError if it is taken."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((server_host(settings), settings.port))
        sock.listen(128)
        sock.setblocking(False)
    except OSError:
        sock.close()
        raise
    return sock


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The price stream runs for as long as the app serves. Only `server.py`
    # switches it on, so tests that build the app never open a connection.
    if app.state.background_work:
        await _restore_risk_state(app)
        app.state.market.start()
    try:
        yield
        await app.state.market.stop()
    finally:
        await dispose_engine()


async def _restore_risk_state(app: FastAPI) -> None:
    """Give the risk engine its memory back (the stop button, the day's
    loss pause) before anything can trade. When the database cannot be read
    right now, nothing is lost: every order still loads it first."""
    try:
        await app.state.paper.start(clock.utc_now())
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        logger.error("risk state not restored at startup type=%s", type(exc).__name__)


@asynccontextmanager
async def _open_store(app: FastAPI) -> AsyncIterator[Store]:
    """One database conversation for work that is not a request's own."""
    state = app.state
    if state.sessions is None:
        state.sessions = session_factory(get_engine(state.settings))
    async with state.sessions() as session:
        yield Store(session)


def create_app(settings: Settings, decisions: Decisions | None = None) -> FastAPI:
    """Build the API. The interactive docs pages are off: they would be
    endpoints without login."""
    app = FastAPI(
        title="ArbiPilot backend",
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=_lifespan,
    )
    app.state.settings = settings
    # When this app object was made; `GET /integrations/server` reports the uptime.
    app.state.started_at = clock.utc_now()
    app.state.readiness = ReadinessCache()
    # Keeps the `/integrations` checks from being run in a loop.
    app.state.check_throttle = CheckThrottle()
    # The database session maker. Made on the first request that needs it.
    app.state.sessions = None
    # Live prices and pair rules. Created here, started by the lifespan.
    app.state.market = MarketData(settings)
    app.state.background_work = False
    # The owner's limits and the one gate every order passes. An unreadable
    # `decisions.yaml` raises here: the app does not start without its limits.
    app.state.decisions = decisions if decisions is not None else load_decisions()
    app.state.risk = RiskEngine(app.state.decisions.risk)
    # The paper account: pretend money in the database, traded against the
    # live prices, every order through the risk engine above.
    app.state.paper = PaperTrading(
        app.state.decisions,
        app.state.risk,
        market=lambda: app.state.market,
        open_store=lambda: _open_store(app),
        mode=settings.trading_mode,
    )
    # Off until `server.py` has seen the Claude API check pass at startup.
    # This is only the startup result: the trading loop (Day 3) keeps its own
    # live switch in the risk engine and must not rely on this alone.
    app.state.new_entries_enabled = False

    origins = settings.frontend_origin_list
    if origins:  # empty until the frontend exists; never "*"
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )

    register_error_handlers(app)
    app.include_router(api_router)
    if settings.is_development:
        # The test order exists in development only: elsewhere it is a 404.
        app.include_router(dev_trading_router, prefix=API_PREFIX)
    return app


@dataclass(frozen=True)
class StartupReport:
    """What the startup checks found, and the lines that say so."""

    settings: Settings
    port_error: str | None
    checks: list[CheckResult] = field(default_factory=list)

    def _check(self, name: str) -> CheckResult:
        for check in self.checks:
            if check.name == name:
                return check
        return CheckResult(name, False, "the check did not run")

    @property
    def claude_ok(self) -> bool:
        return self._check("claude").ok

    @property
    def fatal(self) -> bool:
        """The app must not start without its port, its database or Binance.
        A Claude failure is not fatal: the app starts with new entries off."""
        return (
            self.port_error is not None
            or not self._check("database").ok
            or not self._check("binance").ok
        )

    def lines(self) -> list[str]:
        port = self.settings.port
        database = self._check("database")
        binance = self._check("binance")
        claude = self._check("claude")

        lines = [
            f"{OK} Running on port {port}"
            if self.port_error is None
            else f"{FAILED} Port {port} failed: {self.port_error}",
            f"{OK} Database connected successfully ({database.detail})"
            if database.ok
            else f"{FAILED} Database connection failed: {database.detail}",
            f"{OK} Server connected successfully"
            if binance.ok
            else f"{FAILED} Server connection failed: {binance.detail}",
            f"{OK} Claude API connected successfully"
            if claude.ok
            else f"{FAILED} Claude API connection failed: {claude.detail}",
            f"Environment: {self.settings.app_env.upper()}",
            f"Mode: {self.settings.trading_mode.upper()}",
        ]
        if self.settings.trading_mode == "live":
            lines.append(f"Live confirmed for: {self.settings.live_confirm.strip()}")
        return lines

    def telegram_text(self, failed_tries: int = 0, outage_seconds: float = 0) -> str:
        """The same lines for the owner's Telegram, with the outcome on top.

        `failed_tries` above zero means this start ends an outage: the
        headline then says how long it lasted."""
        if self.fatal:
            headline = "ArbiPilot did NOT start"
        else:
            headline = "ArbiPilot started"
            if failed_tries:
                length = _outage_length(failed_tries, outage_seconds)
                headline += f" after an outage ({length})"
            if not self.claude_ok:
                headline += " - new entries are DISABLED (Claude API down)"
        return "\n".join([headline, *self.lines()])

    def outage_text(self) -> str:
        """The one message that opens an outage (production only)."""
        return "\n".join(
            [
                "ArbiPilot cannot start - it keeps trying by itself",
                *self.lines(),
                "The next message comes when it is running again.",
            ]
        )
