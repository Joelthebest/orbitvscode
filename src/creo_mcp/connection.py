"""Manage the connection to the CREOSON server.

A single :class:`creopyson.Client` is shared across all tool calls.  The
connection is opened lazily on first use and transparently re-established if
the CREOSON session is dropped.  Connection details are read from the
environment so the same server binary works against any Creo workstation:

* ``CREOSON_HOST`` – host running CREOSON (default ``localhost``)
* ``CREOSON_PORT`` – CREOSON port (default ``9056``)
* ``CREO_VERSION`` – optional Creo major version (e.g. ``7``).  Setting this
  is required by CREOSON for a handful of calls (file_regenerate, assemble,
  feature edits, …) on Creo 7 and later.
"""

from __future__ import annotations

import os
import threading
from typing import Optional

import creopyson

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 9056


class CreosonError(RuntimeError):
    """A Creo/CREOSON operation failed; ``str(exc)`` is safe to show the user."""


_client: Optional[creopyson.Client] = None
_lock = threading.Lock()


def _host() -> str:
    return os.environ.get("CREOSON_HOST", DEFAULT_HOST).strip() or DEFAULT_HOST


def _port() -> int:
    raw = os.environ.get("CREOSON_PORT", str(DEFAULT_PORT))
    try:
        return int(raw)
    except (TypeError, ValueError):
        return DEFAULT_PORT


def _unreachable_message(exc: Exception) -> str:
    return (
        f"Cannot reach the CREOSON server at {_host()}:{_port()} ({exc}). "
        "Make sure CREOSON is running (launch CreosonSetup or run "
        "creoson_server) and that Creo Parametric is open, then try again. "
        "See the project README for setup instructions."
    )


def _new_client() -> creopyson.Client:
    client = creopyson.Client(ip_adress=_host(), port=_port())
    try:
        client.connect()
    except ConnectionError as exc:
        raise CreosonError(_unreachable_message(exc)) from exc

    if not client.sessionId:
        raise CreosonError(
            "CREOSON did not return a session id. Is Creo Parametric running "
            "and registered with CREOSON?"
        )

    version = os.environ.get("CREO_VERSION")
    if version:
        try:
            client.creo_set_creo_version(int(version))
        except Exception:
            # Non-fatal: only a few calls need this and we should not block
            # the whole session if the value is unusable.
            pass

    return client


def get_client(force_reconnect: bool = False) -> creopyson.Client:
    """Return a connected CREOSON client, connecting on first use."""
    global _client
    with _lock:
        if force_reconnect:
            _client = None
        if _client is None:
            _client = _new_client()
        return _client


def reset_client() -> None:
    """Drop the cached client so the next call reconnects."""
    global _client
    with _lock:
        _client = None


def call(method: str, *args, **kwargs):
    """Invoke a bound ``creopyson`` client method, normalising errors.

    ``method`` is the name of a method on :class:`creopyson.Client`, e.g.
    ``"drawing_create"`` or ``"file_open"``.  ``ConnectionError`` triggers one
    automatic reconnect-and-retry; any error is re-raised as
    :class:`CreosonError` with a clean message.
    """
    client = get_client()
    try:
        return getattr(client, method)(*args, **kwargs)
    except ConnectionError:
        # Session may have dropped (Creo restarted, etc.). Reconnect once.
        try:
            client = get_client(force_reconnect=True)
            return getattr(client, method)(*args, **kwargs)
        except ConnectionError as exc:
            raise CreosonError(_unreachable_message(exc)) from exc
        except RuntimeError as exc:
            raise CreosonError(str(exc)) from exc
    except RuntimeError as exc:
        # Error reported by Creo itself, surfaced by CREOSON.
        raise CreosonError(str(exc)) from exc
