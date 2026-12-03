"""Log format: one line per event, UTC time, `[DEV]` first in development.

Secrets never reach the logs. Three layers make sure of it:
1. Secret settings are `SecretStr`, and no code logs a connection string.
2. The libraries that log the web addresses they call are quietened, because
   Telegram's address contains the bot token.
3. Every log line is searched for the value of every secret setting, for
   anything shaped like a Telegram bot address and for a Binance signature,
   and those are replaced with `[hidden]`. This happens twice:
   - where the line is made (`install_redaction`), so every destination gets
     a clean line: the terminal today, a log file or a logs endpoint later;
   - again when the terminal writes it (`RedactingFormatter`), as a second net.

What layer 3 cannot do, so nobody trusts it too far:
- It knows only the values in `.env` and those two shapes. A secret written
  in another form (encoded, cut in pieces) is not recognised.
- Values shorter than 8 characters are not searched for.
- It cleans a line's text, its error details and its stack. It does not clean
  extra fields attached to a line (`extra={...}`): Python adds those after
  the line is made. This project logs single-line text only. If logs ever
  become structured (JSON), each field must be cleaned as well.
- It covers lines made the normal way (`logger.info(...)` and friends). It is
  skipped by a record built by hand and passed to `logger.handle()`, by
  `logging.makeLogRecord`, by Python's `warnings` (not sent through logging
  here), and by any library that installs its own record factory afterwards.
  None of these is used in this project today.
- It starts when `setup_logging()` runs. The scripts in `scripts/` that do not
  call it have neither net.
"""

import logging
import re
import time
from typing import Any

from pydantic import SecretStr

from config.environment import message_prefix
from config.settings import Settings

HIDDEN = "[hidden]"

# These log each request's full address at INFO level. Warnings still show.
NOISY_LIBRARIES = ("httpx", "httpx2", "httpcore", "httpcore2", "telegram")

# A Telegram address looks like .../bot<numbers>:<letters>/sendMessage.
TELEGRAM_TOKEN = re.compile(r"bot\d+:[A-Za-z0-9_-]+")

# The signature on a signed Binance request. Not a key, but nobody's business.
SIGNATURE = re.compile(r"signature=[0-9a-fA-F]{16,}")

# Shorter values are not searched for: they would hide ordinary words.
SHORTEST_SECRET = 8


def secret_values(settings: Settings) -> list[str]:
    """The value of every secret setting that is filled in, longest first."""
    values = {
        value.get_secret_value().strip()
        for value in settings.__dict__.values()
        if isinstance(value, SecretStr)
    }
    return sorted(
        (value for value in values if len(value) >= SHORTEST_SECRET),
        key=len,
        reverse=True,
    )


def redact(text: str, secrets: list[str]) -> str:
    """The text with every known secret and secret-shaped part replaced."""
    for secret in secrets:
        text = text.replace(secret, HIDDEN)
    text = SIGNATURE.sub(f"signature={HIDDEN}", text)
    return TELEGRAM_TOKEN.sub(f"bot{HIDDEN}", text)


class RedactingFormatter(logging.Formatter):
    """Formats a line, then removes any secret from it (the traceback too)."""

    def __init__(self, secrets: list[str], **kwargs: str) -> None:
        super().__init__(**kwargs)
        self._secrets = secrets

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record), self._secrets)


# Turns an error into its text, the same way every destination would.
_plain = logging.Formatter()


def _message_text(record: logging.LogRecord) -> str:
    """The line's message with its values filled in.

    A message whose placeholders do not fit its values ("%d" with a text)
    must not break the code that logged it. The values are then left out:
    showing them in another form could slip a secret past the search."""
    try:
        return record.getMessage()
    except Exception as exc:  # noqa: BLE001 - a value's own text may raise anything
        template = record.msg if isinstance(record.msg, str) else "log line"
        return f"{template} (values could not be shown: {type(exc).__name__})"


def _clean(record: logging.LogRecord, secrets: list[str]) -> None:
    record.msg = redact(_message_text(record), secrets)
    # The values are inside the message now. Left on the record, they would
    # hand the uncleaned text to whatever reads the record later.
    record.args = None
    error = record.exc_info
    if isinstance(error, tuple) and error[0] is not None:
        # A destination uses this text when it is already filled in.
        record.exc_text = redact(_plain.formatException(error), secrets)
    # The error object itself is dropped: a destination that formats it again
    # would bring the uncleaned text back. (A tool that needs the object, such
    # as an error tracker, must be given it another way.)
    record.exc_info = None
    if record.stack_info:
        record.stack_info = redact(record.stack_info, secrets)


def install_redaction(secrets: list[str]) -> None:
    """Clean every log line at the moment it is made.

    Python builds each line through one function, the record factory. This
    wraps it: the message gets its values filled in and is cleaned, and so are
    the error details and the stack. Whatever reads the line afterwards, on
    any destination, only finds the cleaned text.

    Calling it again replaces the earlier wrapper instead of adding a second.
    """
    current = logging.getLogRecordFactory()
    make_record = getattr(current, "_redaction_inner", current)

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = make_record(*args, **kwargs)
        try:
            _clean(record, secrets)
        except Exception as exc:  # noqa: BLE001 - logging must never break its caller
            # Nothing of the original line is kept: better a useless line
            # than an uncleaned one.
            record.msg = f"log line could not be built ({type(exc).__name__})"
            record.args = None
            record.exc_info = None
            record.exc_text = None
            record.stack_info = None
        return record

    factory._redaction_inner = make_record  # type: ignore[attr-defined]
    logging.setLogRecordFactory(factory)


def build_formatter(settings: Settings) -> logging.Formatter:
    prefix = message_prefix(settings)
    formatter = RedactingFormatter(
        secret_values(settings),
        fmt=f"{prefix}%(asctime)sZ %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    formatter.converter = time.gmtime  # timestamps in UTC, not laptop time
    return formatter


def setup_logging(settings: Settings, level: int = logging.INFO) -> None:
    """Send every log line to the terminal in the project's format, with the
    secrets removed where each line is made."""
    install_redaction(secret_values(settings))
    handler = logging.StreamHandler()
    handler.setFormatter(build_formatter(settings))
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    for name in NOISY_LIBRARIES:
        logging.getLogger(name).setLevel(logging.WARNING)
