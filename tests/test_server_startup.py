"""`server.py`: the order of startup and the exit codes. Nothing real connects."""

import socket
from collections.abc import Callable

import pytest

import server
from config.decisions import DecisionsError
from config.environment import GuardRailError
from config.server import retry_wait_seconds
from config.settings import Settings, SettingsError
from services.integration_service import CheckResult
from telegram_bot.alerts import TelegramCheckError

OK_CHECKS = [
    CheckResult("database", True, "arbipilot_dev"),
    CheckResult("binance", True),
    CheckResult("claude", True, "test-model"),
]


class _Harness:
    """Replaces the port, the checks, Telegram and uvicorn with recorders."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.checks = list(OK_CHECKS)
        # Results for the first tries, one list per try; then `checks` is used.
        self.check_rounds: list[list[CheckResult]] = []
        self.events: list[str] = []
        self.telegram: list[str] = []
        self.served_apps: list = []
        self.served_sockets: list[socket.socket] = []
        # Raised by the rules check before these tries (None = the rules pass).
        self.guard_errors: list[GuardRailError | None] = []
        self.port_error: OSError | None = None
        # Errors for the first tries at the port; then `port_error` is used.
        self.port_errors: list[OSError | None] = []
        self.sock = socket.socket()
        self.socks: list[socket.socket] = [self.sock]
        # The waits between tries. Nothing really waits.
        self.waits: list[float] = []
        # Telegram refuses this many messages before it works.
        self.telegram_failures = 0
        self.clock = 1000.0

        def fake_bind(settings: Settings) -> socket.socket:
            self.events.append("port")
            error = self.port_errors.pop(0) if self.port_errors else self.port_error
            if error:
                raise error
            if self.sock.fileno() == -1:  # the last try closed it
                self.sock = socket.socket()
                self.socks.append(self.sock)
            return self.sock

        async def fake_checks(settings: Settings) -> list[CheckResult]:
            self.events.append("checks")
            return self.check_rounds.pop(0) if self.check_rounds else self.checks

        async def fake_alert(settings: Settings, text: str) -> None:
            if self.telegram_failures:
                self.telegram_failures -= 1
                raise TelegramCheckError("could not reach Telegram")
            self.events.append("telegram")
            self.telegram.append(text)

        def fake_guard_rails(settings: Settings) -> None:
            self.events.append("rules")
            error = self.guard_errors.pop(0) if self.guard_errors else None
            if error:
                raise error

        async def fake_wait(seconds: float) -> None:
            self.waits.append(seconds)
            self.clock += seconds

        harness = self

        class FakeServer:
            def __init__(self, config: object) -> None:
                self.config = config

            async def serve(self, sockets: list) -> None:
                harness.events.append("serve")
                harness.served_apps.append(self.config.app)
                harness.served_sockets.extend(sockets)

        async def fake_dispose() -> None:
            self.events.append("dispose")

        monkeypatch.setattr(server, "bind_port", fake_bind)
        monkeypatch.setattr(server, "run_startup_checks", fake_checks)
        monkeypatch.setattr(server, "send_alert", fake_alert)
        monkeypatch.setattr(server, "dispose_engine", fake_dispose)
        monkeypatch.setattr(server, "wait", fake_wait)
        monkeypatch.setattr(server, "check_guard_rails", fake_guard_rails)
        monkeypatch.setattr(server, "monotonic", lambda: self.clock)
        monkeypatch.setattr(server.uvicorn, "Server", FakeServer)


@pytest.fixture
def harness(monkeypatch: pytest.MonkeyPatch) -> _Harness:
    harness = _Harness(monkeypatch)
    yield harness
    for sock in harness.socks:
        sock.close()


@pytest.fixture
def production(make_settings: Callable[..., Settings]) -> Settings:
    return make_settings(
        app_env="production", postgres_db="arbipilot_prod", postgres_test_db=""
    )


DATABASE_DOWN = [
    CheckResult("database", False, "could not reach the managed database"),
    CheckResult("binance", True),
    CheckResult("claude", True, "test-model"),
]


async def test_success_prints_the_lines_then_serves(
    harness: _Harness,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert await server.run(make_settings()) == 0
    assert capsys.readouterr().out.splitlines() == [
        "✔ Running on port 3000",
        "✔ Database connected successfully (arbipilot_dev)",
        "✔ Server connected successfully",
        "✔ Claude API connected successfully",
        "Environment: DEVELOPMENT",
        "Mode: SHADOW",
    ]
    # The port is open and the checks are done before anything is announced.
    assert harness.events == ["port", "checks", "telegram", "serve"]
    assert harness.served_apps[0].state.new_entries_enabled is True
    assert harness.telegram[0].startswith("ArbiPilot started")


async def test_database_failure_prints_everything_and_exits_1(
    harness: _Harness,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    harness.checks[0] = CheckResult("database", False, "not configured")
    assert await server.run(make_settings()) == 1
    out = capsys.readouterr().out.splitlines()
    assert out[1] == "✖ Database connection failed: not configured"
    assert len(out) == 6
    assert "serve" not in harness.events
    assert harness.telegram[0].startswith("ArbiPilot did NOT start")
    assert len(harness.telegram) == 1
    # On the laptop a failed start stops at once: no waiting, no second try.
    assert harness.waits == []
    assert harness.events.count("checks") == 1


async def test_port_in_use_exits_1(
    harness: _Harness,
    make_settings: Callable[..., Settings],
    capsys: pytest.CaptureFixture[str],
) -> None:
    harness.port_error = OSError(48, "Address already in use")
    assert await server.run(make_settings()) == 1
    assert capsys.readouterr().out.startswith(
        "✖ Port 3000 failed: Address already in use"
    )
    assert "serve" not in harness.events
    assert harness.waits == []
    assert len(harness.telegram) == 1


async def test_claude_failure_starts_with_new_entries_off(
    harness: _Harness, make_settings: Callable[..., Settings]
) -> None:
    harness.checks[2] = CheckResult("claude", False, "key was refused")
    assert await server.run(make_settings()) == 0
    assert harness.events[-1] == "serve"
    assert harness.served_apps[0].state.new_entries_enabled is False
    assert "new entries are DISABLED" in harness.telegram[0]


async def test_a_telegram_problem_does_not_stop_the_app(
    harness: _Harness,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken_alert(settings: Settings, text: str) -> None:
        raise TelegramCheckError("could not reach Telegram")

    monkeypatch.setattr(server, "send_alert", broken_alert)
    assert await server.run(make_settings()) == 0
    assert harness.events[-1] == "serve"


@pytest.mark.parametrize(
    "error",
    [
        GuardRailError("mainnet Binance keys must be empty in development"),
        SettingsError("Invalid .env settings -> JWT_SECRET: Field required"),
    ],
)
def test_a_settings_problem_prints_one_line_and_connects_to_nothing(
    harness: _Harness,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    error: Exception,
) -> None:
    def refuse() -> Settings:
        raise error

    monkeypatch.setattr(server, "get_settings", refuse)
    assert server.main() == 1
    assert capsys.readouterr().out.splitlines() == [f"✖ Startup refused: {error}"]
    assert harness.events == []


def test_an_unplanned_error_exits_1_without_a_traceback(
    harness: _Harness,
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    async def explode(settings: Settings) -> list[CheckResult]:
        raise RuntimeError("something with test-key inside")

    monkeypatch.setattr(server, "get_settings", make_settings)
    monkeypatch.setattr(server, "setup_logging", lambda settings: None)
    monkeypatch.setattr(server, "run_startup_checks", explode)
    assert server.main() == 1
    captured = capsys.readouterr()
    assert "✖ Startup failed: unexpected error (RuntimeError)" in captured.out
    assert "test-key" not in captured.out + captured.err


def test_unreadable_risk_limits_print_one_line_and_connect_to_nothing(
    harness: _Harness,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def refuse() -> None:
        raise DecisionsError("decisions.yaml: the key `risk` is written twice")

    monkeypatch.setattr(server, "load_decisions", refuse)
    assert server.main() == 1
    assert capsys.readouterr().out.splitlines() == [
        "✖ Startup refused: decisions.yaml: the key `risk` is written twice"
    ]
    assert harness.events == []


# --- Production: a failed start waits and tries again (brief section 6) ---


@pytest.mark.parametrize(
    ("failed_tries", "seconds"),
    [(1, 5), (2, 10), (3, 20), (4, 40), (5, 80), (6, 160), (7, 300), (8, 300)],
)
def test_the_wait_doubles_and_stops_growing_at_five_minutes(
    failed_tries: int, seconds: int
) -> None:
    assert retry_wait_seconds(failed_tries) == seconds


def test_the_wait_stays_at_five_minutes_however_long_the_outage() -> None:
    assert retry_wait_seconds(10_000) == 300


async def test_production_waits_and_tries_again_with_one_alert_per_outage(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN, DATABASE_DOWN, DATABASE_DOWN]
    assert await server.run(production) == 0
    assert harness.waits == [5, 10, 20]
    assert harness.events.count("checks") == 4
    assert harness.events[-1] == "serve"
    # One message when the outage begins, one when it is over. Nothing between.
    assert len(harness.telegram) == 2
    assert harness.telegram[0].startswith("ArbiPilot cannot start")
    assert "could not reach the managed database" in harness.telegram[0]
    assert harness.telegram[1].startswith("ArbiPilot started after an outage")
    assert "3 failed tries" in harness.telegram[1]
    assert harness.served_apps[0].state.new_entries_enabled is True


async def test_production_closes_the_port_between_tries(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN]
    first = harness.sock
    assert await server.run(production) == 0
    assert first.fileno() == -1  # closed after the failed try
    assert harness.events.count("port") == 2
    # What is served is the open port of the last try, not the closed one.
    assert harness.served_sockets == [harness.sock]
    assert harness.sock.fileno() != -1


async def test_production_closes_the_database_connections_between_tries(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN, DATABASE_DOWN]
    assert await server.run(production) == 0
    assert harness.events.count("dispose") == 2
    # Closed before the wait, so nothing stays open while the app sleeps.
    first_try = harness.events[: harness.events.index("rules")]
    assert first_try == ["port", "checks", "dispose", "telegram"]


async def test_the_rules_are_checked_again_before_every_new_try(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN, DATABASE_DOWN]
    assert await server.run(production) == 0
    assert harness.events.count("rules") == 2


async def test_a_start_that_waited_past_its_live_date_is_refused(
    harness: _Harness, production: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    # Live mode is confirmed for one UTC date. The outage lasts past midnight:
    # the app must not come up live on a day the owner did not confirm.
    refusal = GuardRailError(
        "live mode needs LIVE_CONFIRM set to today's UTC date (YYYY-MM-DD)"
    )
    harness.check_rounds = [DATABASE_DOWN, DATABASE_DOWN]
    harness.guard_errors = [None, refusal]
    assert await server.run(production) == 1
    assert "serve" not in harness.events
    assert capsys.readouterr().out.splitlines()[-1] == f"✖ Startup refused: {refusal}"
    assert harness.telegram[-1] == f"ArbiPilot stopped trying to start: {refusal}"
    assert harness.events.count("checks") == 2  # no third try


async def test_production_tries_again_when_the_port_is_taken(
    harness: _Harness, production: Settings
) -> None:
    harness.port_errors = [OSError(98, "Address already in use")]
    assert await server.run(production) == 0
    assert harness.waits == [5]
    assert harness.telegram[0].startswith("ArbiPilot cannot start")
    assert harness.events[-1] == "serve"


async def test_the_outage_alert_is_sent_again_until_telegram_takes_it(
    harness: _Harness, production: Settings
) -> None:
    # The network is down for everything: the first alert cannot leave either.
    harness.check_rounds = [DATABASE_DOWN, DATABASE_DOWN, DATABASE_DOWN]
    harness.telegram_failures = 2
    assert await server.run(production) == 0
    assert [text.split("\n")[0][:22] for text in harness.telegram] == [
        "ArbiPilot cannot start",
        "ArbiPilot started afte",
    ]


async def test_the_recovery_message_says_how_long_the_outage_lasted(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN] * 7  # waits 5+10+20+40+80+160+300 s
    assert await server.run(production) == 0
    assert "7 failed tries, about 10 minutes" in harness.telegram[-1]


async def test_a_short_outage_is_reported_as_under_a_minute(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN]
    assert await server.run(production) == 0
    assert "1 failed try, under a minute" in harness.telegram[-1]


async def test_production_claude_failure_alone_starts_without_waiting(
    harness: _Harness, production: Settings
) -> None:
    harness.checks[2] = CheckResult("claude", False, "key was refused")
    assert await server.run(production) == 0
    assert harness.waits == []
    assert harness.served_apps[0].state.new_entries_enabled is False
    assert "new entries are DISABLED" in harness.telegram[0]


async def test_after_an_outage_a_claude_failure_is_still_reported(
    harness: _Harness, production: Settings
) -> None:
    harness.check_rounds = [DATABASE_DOWN]
    harness.checks[2] = CheckResult("claude", False, "key was refused")
    assert await server.run(production) == 0
    assert harness.telegram[-1].startswith("ArbiPilot started after an outage")
    assert "new entries are DISABLED" in harness.telegram[-1]
    assert harness.served_apps[0].state.new_entries_enabled is False


async def test_production_prints_the_lines_of_every_try(
    harness: _Harness, production: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    harness.check_rounds = [DATABASE_DOWN]
    assert await server.run(production) == 0
    out = capsys.readouterr().out.splitlines()
    assert (
        out.count("✖ Database connection failed: could not reach the managed database")
        == 1
    )
    assert out.count("✔ Database connected successfully (arbipilot_dev)") == 1
    assert out.count("Environment: PRODUCTION") == 2
