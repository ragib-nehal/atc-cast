"""One cached context layer: shared refreshes, a minimum interval, Retry-After, and last-good data."""

import logging
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from xml.etree.ElementTree import ParseError

from atc_context.providers import utc


class UpstreamError(Exception):
    """A provider request failed. retry_after is the wait in seconds the provider asked for, if any."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


log = logging.getLogger("atc_api")

# Malformed provider data fails the refresh; it never becomes items.
PARSE_ERRORS = (ParseError, ValueError, TypeError, AttributeError, KeyError)


class LayerCache:
    """Serve one layer, refreshing it at most once per interval however many visitors ask.

    A refresh holds the lock, so concurrent visitors wait for that one upstream
    call and then share its result. A failed refresh keeps the last good items
    and marks the layer stale; with nothing good yet, the layer is unavailable.
    """

    def __init__(self, name: str, source: str, source_url: str, coverage: str,
                 fetch: Callable[[], str], parse: Callable[[str], tuple[list[dict], int]],
                 min_interval_s: float, clock: Callable[[], float],
                 data_as_of: Callable[[list[dict]], str | None] = lambda items: None):
        self.name, self.source, self.source_url, self.coverage = name, source, source_url, coverage
        self._fetch, self._parse, self._data_as_of = fetch, parse, data_as_of
        self._interval, self._clock = min_interval_s, clock
        self._lock = threading.Lock()
        self._attempted = float("-inf")
        self._retry_at = float("-inf")
        self._good: dict | None = None
        self._failed = False
        self.last_error: str | None = None

    def layer(self) -> dict:
        with self._lock:
            now = self._clock()
            if now - self._attempted >= self._interval and now >= self._retry_at:
                self._refresh(now)
            return self._current()

    def _refresh(self, now: float) -> None:
        self._attempted = now
        try:
            items, rejected = self._parse(self._fetch())
        except UpstreamError as error:
            if error.retry_after:
                self._retry_at = now + error.retry_after
            self._fail(str(error))
            return
        except PARSE_ERRORS as error:
            self._fail(f"unreadable response: {error}")
            return
        self._good = {
            "source": self.source, "source_url": self.source_url,
            "retrieved_at": utc(datetime.fromtimestamp(now, timezone.utc)),
            "data_as_of": self._data_as_of(items), "coverage": self.coverage, "is_illustrative": False,
            "state": "available", "rejected_count": rejected, "items": items,
        }
        self._failed, self.last_error = False, None

    def _fail(self, message: str) -> None:
        self._failed, self.last_error = True, message
        kept = "keeping the last good data" if self._good else "no data yet"
        log.warning("%s refresh failed (%s); %s", self.name, message, kept)

    def _current(self) -> dict:
        if self._good is None:
            return {"source": self.source, "source_url": self.source_url, "retrieved_at": None,
                    "data_as_of": None, "coverage": self.coverage, "is_illustrative": False,
                    "state": "unavailable", "rejected_count": 0, "items": []}
        return {**self._good, "state": "stale" if self._failed else "available"}
