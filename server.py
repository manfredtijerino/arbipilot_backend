"""Where the app starts:  python server.py

Order (docs/project-brief.md section 6):
1. Read `.env` and apply the development/production guard rails, then read
   the risk limits in `decisions.yaml`. A problem here prints one line and
   stops before anything connects.
2. Open the port, then check the database, Binance and the Claude API.
3. Print the status lines. Each one is already true when it is printed.
4. If the port, the database or Binance failed:
   - development: stop with exit code 1, so the error is seen at once;
   - production: wait and try again (5 s, 10 s, 20 s ... up to 5 minutes),
     with one Telegram message when the outage begins and one when it ends.
   A Claude API failure does not stop the app: it starts with new entries off.
5. Tell the owner on Telegram, then serve the API.

This file only wires things together. The logic lives in `config/`,
`services/` and the other packages.
"""

import asyncio
import logging
import socket
import sys
from time import monotonic

import uvicorn

from config.database import dispose_engine
from config.decisions import Decisions, DecisionsError, load_decisions
from config.environment import GuardRailError, check_guard_rails
from config.logging import setup_logging
from config.server import (
    FAILED,
    StartupReport,
    bind_port,
    create_app,
    retry_wait_seconds,
)
from config.settings import Settings, SettingsError, get_settings
from services.integration_service import run_startup_checks
from telegram_bot.alerts import TelegramCheckError, send_alert

logger = logging.getLogger("server")


def open_port(settings: Settings) -> tuple[socket.socket | None, str | None]:
    """The listening socket, or a plain reason why the port could not be opened."""
    try:
        return bind_port(settings), None
    except OSError as exc:
        reason = exc.strerror or type(exc).__name__
        return None, f"{reason} (is another copy of the app running?)"


async def notify_owner(settings: Settings, text: str) -> bool:
    """Send one message to Telegram. A Telegram problem never stops the app;
    the answer says whether the message left."""
    try:
        await send_alert(settings, text)
    except TelegramCheckError as exc:
        logger.warning("startup message not sent to Telegram: %s", exc)
        return False
    return True


async def wait(seconds: float) -> None:
    """The pause between two tries."""
    await asyncio.sleep(seconds)


async def check_once(settings: Settings) -> tuple[socket.socket | None, StartupReport]:
    """One try: open the port, run the checks, print the status lines."""
    sock, port_error = open_port(settings)
    report = StartupReport(
        settings=settings,
        port_error=port_error,
        checks=await run_startup_checks(settings),
    )
    for line in report.lines():
        print(line, flush=True)
    return sock, report


async def run(settings: Settings, decisions: Decisions | None = None) -> int:
    """Start the app. Returns the process exit code."""
    failed_tries = 0
    outage_began = 0.0
    outage_announced = False
    while True:
        sock, report = await check_once(settings)
        if not report.fatal and sock is not None:
            break
        if sock is not None:
            sock.close()
        await dispose_engine()
        if not settings.is_production:
            await notify_owner(settings, report.telegram_text())
            return 1
        # Production restarts a stopped app at once, so stopping here would
        # become a loop with one message per restart. Stay alive instead.
        if failed_tries == 0:
            outage_began = monotonic()
        failed_tries += 1
        if not outage_announced:  # also tried again while Telegram itself is down
            outage_announced = await notify_owner(settings, report.outage_text())
        seconds = retry_wait_seconds(failed_tries)
        logger.warning(
            "startup failed tries=%d next_try_in_seconds=%d", failed_tries, seconds
        )
        await wait(seconds)
        # The rules were checked when the settings were read. Time has passed
        # since: live mode is confirmed for one UTC date only, so a start
        # that waited past midnight must be refused, not served.
        try:
            check_guard_rails(settings)
        except GuardRailError as exc:
            print(f"{FAILED} Startup refused: {exc}", flush=True)
            await notify_owner(settings, f"ArbiPilot stopped trying to start: {exc}")
            return 1

    await notify_owner(
        settings, report.telegram_text(failed_tries, monotonic() - outage_began)
    )

    app = create_app(settings, decisions)
    app.state.new_entries_enabled = report.claude_ok
    app.state.background_work = True  # start the price stream with the server
    if not report.claude_ok:
        logger.warning("claude api unavailable: new entries are disabled")

    # log_config=None keeps our own log format (UTC, [DEV] prefix) for uvicorn too.
    server = uvicorn.Server(uvicorn.Config(app, log_config=None))
    await server.serve(sockets=[sock])
    return 0


def main() -> int:
    try:
        settings = get_settings()
        decisions = load_decisions()  # the risk limits; no limits, no start
    except (SettingsError, GuardRailError, DecisionsError) as exc:
        # One clear line, then stop: nothing has connected yet.
        print(f"{FAILED} Startup refused: {exc}", flush=True)
        return 1
    setup_logging(settings)
    try:
        return asyncio.run(run(settings, decisions))
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        # Through the logger, so the line is in our format with secrets hidden.
        logger.error("startup failed unexpectedly type=%s", type(exc).__name__)
        print(f"{FAILED} Startup failed: unexpected error ({type(exc).__name__})")
        return 1


if __name__ == "__main__":
    sys.exit(main())
