# SPDX-License-Identifier: MIT
"""ScriptHook Python SDK (optional).

A ScriptHook function is a plain UNIX filter: stdin is the input, stdout is the
output, stderr is the logs. On the platform the runtime shim redirects ``print``
to stderr and reserves the real stdout for :func:`output` (handed over via the
``SH_STDOUT_FD`` env var). This module is thin sugar over the streams: you can
read ``sys.stdin`` and write ``sys.stdout`` yourself and ignore it entirely.
"""
import json
import os
import sys
import time

__version__ = "0.1.0"
__all__ = ["input", "raw_input_bytes", "output", "log", "warn", "error", "request", "email"]

_START = time.monotonic()
_raw = None
_output_done = False

# The shim saved the real stdout fd here (having pointed fd 1 at stderr so
# print() can't corrupt output). Off-platform (no shim) we fall back to fd 1.
try:
    _OUT_FD = int(os.environ.get("SH_STDOUT_FD", "1"))
except ValueError:
    _OUT_FD = 1


def raw_input_bytes():
    """Read all of stdin to EOF as bytes. Cached across calls."""
    global _raw
    if _raw is None:
        _raw = sys.stdin.buffer.read()
    return _raw


def input():
    """Read stdin and JSON-parse it. Empty stdin returns ``None``."""
    data = raw_input_bytes()
    if not data:
        return None
    return json.loads(data)


def output(value, status=None, headers=None):
    """Write the function's result to stdout. May be called at most once.

    A ``bytes`` value is written verbatim, a ``str`` as-is, anything else is
    JSON-encoded. With ``status`` or ``headers`` the value is wrapped in the
    sync-webhook response envelope so the function controls the reply.
    """
    global _output_done
    if _output_done:
        raise RuntimeError("output() may only be called once")
    # Build everything first: a call that raises here (bytes with status or
    # headers, a value json can't encode) hasn't used up the one output.
    payload = _serialize(value, status, headers)
    _output_done = True
    view = memoryview(payload)
    while view:  # os.write may write only part of a large payload
        view = view[os.write(_OUT_FD, view):]


def _serialize(value, status, headers):
    if status is not None or headers is not None:
        if isinstance(value, (bytes, bytearray)):
            raise TypeError("output() with status or headers takes a str or JSON value, not bytes")
        env = {"body": value}
        if status is not None:
            env["status"] = status
        if headers is not None:
            env["headers"] = headers
        return (json.dumps({"$scripthook": env}) + "\n").encode()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, str):
        return value.encode() if value.endswith("\n") else (value + "\n").encode()
    return (json.dumps(value) + "\n").encode()


def _emit(level, args):
    ms = int((time.monotonic() - _START) * 1000)
    prefix = f"[+{ms}ms {level}] "
    msg = " ".join(str(a) for a in args).rstrip("\n")
    # Prefix every line, so a multi-line message (a traceback) stays parseable.
    sys.stderr.write("".join(prefix + line + "\n" for line in msg.split("\n")))
    sys.stderr.flush()


def log(*args):
    """Log a diagnostic line to stderr (never stdout)."""
    _emit("LOG", args)


def warn(*args):
    """Log a warning to stderr."""
    _emit("WARN", args)


def error(*args):
    """Log an error to stderr."""
    _emit("ERROR", args)


def request():
    """The HTTP request that triggered a webhook run, or ``None``.

    Parsed from ``SH_REQUEST``; ``None`` for cron/manual runs.
    """
    s = os.environ.get("SH_REQUEST")
    if not s:
        return None
    try:
        return json.loads(s)
    except ValueError:
        return None


def email():
    """The envelope of the email that triggered an email run, or ``None``.

    Parsed from ``SH_EMAIL``: from, envelope_from, to, subject, message_id,
    SPF/DKIM verdicts. The raw RFC822 message is stdin; parse it with the
    stdlib ``email`` module via ``email.message_from_bytes(raw_input_bytes())``.
    """
    s = os.environ.get("SH_EMAIL")
    if not s:
        return None
    try:
        return json.loads(s)
    except ValueError:
        return None
