"""Retry rules for statements sent through an Aurora MySQL cluster group routing endpoint.

The routing layer rejects (it does not queue) statements on objects that are being cut over,
and it reports stale routing data with its own error codes. The codes below are the ones the
preview documentation lists for data movement and data mapping changes.

    run_in_transaction(connect, work)      # work(conn) issues the statements of ONE transaction

Rules applied:
  * 63927 / 63923 (object is moving) and 1412 (stale mapping): nothing was applied; retry.
  * 63928, 1180, 1317, 1205, 1213: the transaction was rolled back; retry it from the start.
  * 1927, 2013, 2006: the connection is gone and a COMMIT may or may not have been applied.
    Retried only when the caller says the transaction is idempotent; otherwise AmbiguousCommit.
"""
from __future__ import annotations

import logging
import random
import time
from typing import Callable, TypeVar

T = TypeVar("T")
log = logging.getLogger("router_retry")

NOT_APPLIED = {63927, 63923, 1412}
ROLLED_BACK = {63928, 1180, 1317, 1205, 1213}
CONNECTION_LOST = {1927, 2013, 2006}


class AmbiguousCommit(Exception):
    """The connection dropped and the outcome of the transaction is unknown."""


def code_of(error: Exception) -> int | None:
    """MySQL error number of a driver exception, as an unsigned 16-bit value.

    The group's own codes are above 32767. PyMySQL 2.2.8 decoded the error number as a signed
    short, so 63927 arrives as -1609; fold it back before comparing.
    """
    args = getattr(error, "args", ())
    if not args or not isinstance(args[0], int):
        return None
    return args[0] % 65536 if args[0] < 0 else args[0]


def run_in_transaction(connect: Callable[[], object], work: Callable[[object], T], *, idempotent: bool = False,
                       attempts: int = 10, base_delay: float = 0.1, max_delay: float = 3.0,
                       holder: dict | None = None, stats: dict | None = None) -> T:
    """Run `work` in one transaction with the retry rules above. `holder` keeps the connection between calls."""
    holder = holder if holder is not None else {}
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        conn = holder.get("conn")
        try:
            if conn is None:
                conn = holder["conn"] = connect()
            conn.begin()
            result = work(conn)
            conn.commit()
            return result
        except Exception as error:  # noqa: BLE001 - driver-specific exception types
            code, last = code_of(error), error
            if stats is not None:
                stats[code] = stats.get(code, 0) + 1
            if code in CONNECTION_LOST or code is None:
                _discard(holder)
                if code is None and not _looks_like_connection_error(error):
                    raise
                if not idempotent:
                    raise AmbiguousCommit(str(error)) from error
            elif code in NOT_APPLIED or code in ROLLED_BACK:
                _rollback(holder)
            else:
                _rollback(holder)
                raise
            delay = min(max_delay, base_delay * 2 ** (attempt - 1)) * random.uniform(0.5, 1.0)
            log.warning("retry %d after error %s in %.2f s", attempt, code, delay)
            time.sleep(delay)
    raise last if last else RuntimeError("no attempts made")


def _rollback(holder: dict) -> None:
    try:
        holder["conn"].rollback()
    except Exception:  # noqa: BLE001 - the session may already be gone
        _discard(holder)


def _discard(holder: dict) -> None:
    conn = holder.pop("conn", None)
    try:
        if conn is not None:
            conn.close()
    except Exception:  # noqa: BLE001
        pass


def _looks_like_connection_error(error: Exception) -> bool:
    return isinstance(error, (ConnectionError, TimeoutError, OSError)) or type(error).__name__ in ("InterfaceError", "OperationalError")
