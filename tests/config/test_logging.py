import logging
from collections.abc import Iterator

import pytest

from config.logging import NOISY_LIBRARIES, build_formatter, setup_logging


def record(message: str) -> logging.LogRecord:
    return logging.LogRecord(
        name="arbipilot.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=None,
        exc_info=None,
    )


def test_development_lines_start_with_dev(make_settings):
    line = build_formatter(make_settings()).format(record("shadow fill BTCUSDT"))
    assert line.startswith("[DEV] ")
    assert line.endswith("INFO arbipilot.test: shadow fill BTCUSDT")


def test_production_lines_have_no_prefix(make_settings):
    settings = make_settings(
        app_env="production", postgres_db="arbipilot_prod", postgres_test_db=""
    )
    line = build_formatter(settings).format(record("started"))
    assert not line.startswith("[DEV]")
    assert "Z INFO arbipilot.test: started" in line


def test_lines_are_single_line_with_utc_time(make_settings):
    line = build_formatter(make_settings()).format(record("one event"))
    assert "\n" not in line
    # "[DEV] 2026-11-12T10:00:00Z INFO ..."
    timestamp = line.split(" ")[1]
    assert len(timestamp) == 20 and timestamp.endswith("Z") and "T" in timestamp


def test_a_secret_setting_never_appears_in_a_line(make_settings):
    settings = make_settings(anthropic_api_key="test-key-0001")
    line = build_formatter(settings).format(record("calling with test-key-0001 now"))
    assert "test-key-0001" not in line
    assert line.endswith("calling with [hidden] now")


def test_a_telegram_address_never_shows_the_bot_token(make_settings):
    # Even a token that is not the configured one is hidden, by its shape.
    message = 'POST https://api.telegram.org/bot123456:test-token_AB/sendMessage "200"'
    line = build_formatter(make_settings()).format(record(message))
    assert "test-token_AB" not in line
    assert "bot[hidden]/sendMessage" in line


def test_a_binance_request_signature_is_hidden(make_settings):
    signature = "ab12" * 16
    message = (
        f"GET https://api.binance.com/api/v3/account?timestamp=1&signature={signature}"
    )
    line = build_formatter(make_settings()).format(record(message))
    assert signature not in line
    assert line.endswith("timestamp=1&signature=[hidden]")


def test_a_secret_inside_an_error_traceback_is_hidden(make_settings):
    settings = make_settings(telegram_bot_token="test-token-0001")
    try:
        raise RuntimeError("failed for test-token-0001")
    except RuntimeError:
        import sys

        failed = record("request failed")
        failed.exc_info = sys.exc_info()
    assert "test-token-0001" not in build_formatter(settings).format(failed)


@pytest.fixture
def clean_logging() -> Iterator[None]:
    """Undoes what a test's `setup_logging` did to Python's logging.

    pytest keeps its own handlers on the root logger and swaps them between
    the phases of a test, so those are never touched here: only the handlers
    the test itself added are removed, and the ones it removed are put back.
    """
    root = logging.getLogger()

    def ours(handlers: list[logging.Handler]) -> list[logging.Handler]:
        return [h for h in handlers if "pytest" not in type(h).__module__]

    before, level = ours(root.handlers), root.level
    factory = logging.getLogRecordFactory()
    library_levels = {name: logging.getLogger(name).level for name in NOISY_LIBRARIES}
    yield
    for handler in ours(root.handlers):
        if handler not in before:
            root.removeHandler(handler)
    for handler in before:
        if handler not in root.handlers:
            root.addHandler(handler)
    root.setLevel(level)
    logging.setLogRecordFactory(factory)
    for name, old in library_levels.items():
        logging.getLogger(name).setLevel(old)


class Collector(logging.Handler):
    """A second place log lines go to, added after setup and knowing nothing
    about secrets: a stand-in for a log file or the logs endpoint."""

    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.records: list[logging.LogRecord] = []
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        self.lines.append(self.format(record))


@pytest.fixture
def collector(clean_logging: None) -> Iterator[Collector]:
    handler = Collector()
    yield handler
    logging.getLogger().removeHandler(handler)


def start(settings, collector: Collector) -> logging.Logger:
    setup_logging(settings)
    logging.getLogger().addHandler(collector)
    return logging.getLogger("arbipilot.test")


def test_request_logging_libraries_are_quietened(make_settings, clean_logging):
    setup_logging(make_settings())
    for name in ("httpx", "httpx2", "httpcore", "telegram"):
        assert logging.getLogger(name).getEffectiveLevel() == logging.WARNING


# --- Secrets are removed where a line is made, so every destination is clean ---


def test_a_second_destination_never_sees_a_secret(make_settings, collector):
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("calling with test-key-0001 now")
    assert collector.lines == ["INFO arbipilot.test: calling with [hidden] now"]


def test_a_secret_passed_as_a_value_is_hidden_too(make_settings, collector):
    log = start(make_settings(postgres_password="test-pass-0001"), collector)
    log.warning("connect failed for %s after %d tries", "test-pass-0001", 3)
    assert collector.lines == [
        "WARNING arbipilot.test: connect failed for [hidden] after 3 tries"
    ]
    # Nothing on the record itself still carries the value.
    assert "test-pass-0001" not in repr(collector.records[0].__dict__)


def test_error_details_are_clean_for_a_second_destination(make_settings, collector):
    log = start(make_settings(telegram_bot_token="test-token-0001"), collector)
    try:
        raise RuntimeError("failed for test-token-0001")
    except RuntimeError:
        log.exception("request failed")
    assert "RuntimeError: failed for [hidden]" in collector.lines[0]
    assert "test-token-0001" not in collector.lines[0]
    # The error object is gone from the record, so no destination can format
    # the uncleaned text again.
    assert collector.records[0].exc_info is None
    assert "test-token-0001" not in repr(collector.records[0].__dict__)


def test_asking_for_error_details_when_there_is_no_error_is_harmless(
    make_settings, collector
):
    log = start(make_settings(), collector)
    log.info("nothing went wrong", exc_info=True)
    assert collector.lines[0].startswith("INFO arbipilot.test: nothing went wrong")


def test_a_value_whose_own_text_fails_does_not_break_the_caller(
    make_settings, collector
):
    class Broken:
        def __str__(self) -> str:
            raise RuntimeError("test-key-0001")

        __repr__ = __str__

    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("value is %s", Broken())  # must not raise
    assert collector.lines == [
        "INFO arbipilot.test: value is %s (values could not be shown: RuntimeError)"
    ]


def test_a_message_that_cannot_be_read_at_all_becomes_a_fixed_line(
    make_settings, collector
):
    class Broken:
        def __str__(self) -> str:
            raise RuntimeError("test-key-0001")

    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info(Broken(), "an unused value")  # must not raise
    assert len(collector.lines) == 1
    assert "test-key-0001" not in collector.lines[0]


def test_values_given_by_name_are_cleaned(make_settings, collector):
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("key=%(key)s pair=%(pair)s", {"key": "test-key-0001", "pair": "BTCUSDT"})
    assert collector.lines == ["INFO arbipilot.test: key=[hidden] pair=BTCUSDT"]


def test_known_limit_extra_fields_are_not_cleaned(make_settings, collector):
    # Written down on purpose (see the top of config/logging.py): Python adds
    # these after the line is made. If this test ever fails, the limit is gone
    # and the note can be removed.
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("order sent", extra={"address": "test-key-0001"})
    assert collector.lines == ["INFO arbipilot.test: order sent"]
    assert collector.records[0].address == "test-key-0001"


def test_the_stack_of_a_line_is_clean_too(make_settings, collector):
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    # The stack quotes the source line that made the call, value included.
    log.info("here: test-key-0001", stack_info=True)
    assert "Stack (most recent call last)" in collector.lines[0]
    assert "test-key-0001" not in collector.lines[0]


def test_token_and_signature_shapes_are_hidden_for_a_second_destination(
    make_settings, collector
):
    log = start(make_settings(), collector)
    signature = "ab12" * 16
    log.info("POST https://api.telegram.org/bot123456:test-token_AB/sendMessage")
    log.info("GET /api/v3/account?timestamp=1&signature=%s", signature)
    assert collector.lines == [
        "INFO arbipilot.test: POST https://api.telegram.org/bot[hidden]/sendMessage",
        "INFO arbipilot.test: GET /api/v3/account?timestamp=1&signature=[hidden]",
    ]


def test_an_ordinary_line_is_left_exactly_as_written(make_settings, collector):
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("paper fill %s qty=%s price=%s", "BTCUSDT", "0.00039", "61250.10")
    assert collector.lines == [
        "INFO arbipilot.test: paper fill BTCUSDT qty=0.00039 price=61250.10"
    ]


def test_a_line_with_wrong_placeholders_neither_crashes_nor_leaks(
    make_settings, collector
):
    # "%d" cannot show a text value. Logging must never break the caller.
    log = start(make_settings(anthropic_api_key="test-key-0001"), collector)
    log.info("tries=%d", "test-key-0001")
    assert len(collector.lines) == 1
    assert "test-key-0001" not in collector.lines[0]
    assert collector.lines[0].endswith(
        "tries=%d (values could not be shown: TypeError)"
    )


def test_setting_up_twice_does_not_stack_two_erasers(make_settings, clean_logging):
    before = logging.getLogRecordFactory()
    setup_logging(make_settings())
    setup_logging(make_settings())
    # The eraser wraps the factory that was there before, once.
    assert logging.getLogRecordFactory()._redaction_inner is before
    assert len(logging.getLogger().handlers) == 1


def test_another_factory_installed_in_between_is_kept(make_settings, collector):
    setup_logging(make_settings(anthropic_api_key="test-key-0001"))
    ours = logging.getLogRecordFactory()
    seen: list[str] = []

    def theirs(*args, **kwargs) -> logging.LogRecord:
        record = ours(*args, **kwargs)
        seen.append(record.getMessage())
        return record

    theirs.wrapped = ours  # a common name; ours must not mistake it for its own
    logging.setLogRecordFactory(theirs)
    log = start(make_settings(anthropic_api_key="test-key-0002"), collector)
    log.info("value test-key-0002")
    # Their factory still runs, inside ours: it sees the line before the new
    # secrets are removed, and every destination gets the cleaned one.
    assert seen == ["value test-key-0002"]
    assert collector.lines == ["INFO arbipilot.test: value [hidden]"]
    assert logging.getLogRecordFactory()._redaction_inner is theirs


def test_a_second_setup_uses_the_new_secrets(make_settings, collector):
    setup_logging(make_settings(anthropic_api_key="test-key-0001"))
    log = start(make_settings(anthropic_api_key="test-key-0002"), collector)
    log.info("old test-key-0001 new test-key-0002")
    assert collector.lines == ["INFO arbipilot.test: old test-key-0001 new [hidden]"]


def test_a_switched_off_line_costs_nothing(make_settings, collector):
    log = start(make_settings(), collector)

    class Explodes:
        def __str__(self) -> str:
            raise AssertionError("a debug line was built although debug is off")

    log.debug("detail %s", Explodes())
    assert collector.lines == []
