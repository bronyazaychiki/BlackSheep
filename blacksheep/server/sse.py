"""
This module offer built-in functions for Server Sent Events.
"""

import asyncio
from typing import AsyncIterable, Callable

from blacksheep.contents import ServerSentEvent, StreamedContent, TextServerSentEvent
from blacksheep.messages import Response
from blacksheep.scribe import write_sse

__all__ = [
    "ServerSentEvent",
    "TextServerSentEvent",
    "ServerSentEventsContent",
    "ServerSentEventsResponse",
    "EventsProvider",
]


EventsProvider = Callable[[], AsyncIterable[ServerSentEvent]]


class ServerSentEventsContent(StreamedContent):
    """
    A specialized kind of StreamedContent that can be used to stream
    Server-Sent Events to a client.

    Args:
        events_provider: An async generator callable that yields
            :class:`ServerSentEvent` instances.
        max_events: Optional upper bound on the number of events to emit.
            When set, the stream is automatically terminated after this many
            events have been written. ``None`` (the default) means unlimited.
    """

    def __init__(
        self,
        events_provider: EventsProvider,
        max_events: int | None = None,
    ):
        super().__init__(
            b"text/event-stream",
            self.write_events(events_provider, max_events),
        )

    @staticmethod
    def write_events(
        events_provider: EventsProvider,
        max_events: int | None = None,
    ) -> Callable[[], AsyncIterable[bytes]]:
        async def write_events():
            events_count = 0
            try:
                async for event in events_provider():
                    # Check whether the running task has been cancelled
                    # (e.g. the client disconnected). If so, stop the
                    # generator promptly to avoid wasting CPU cycles.
                    current_task = asyncio.current_task()
                    if current_task is not None and current_task.cancelled():
                        break

                    yield write_sse(event)
                    events_count += 1

                    if max_events is not None and events_count >= max_events:
                        break
            except asyncio.CancelledError:
                # Client disconnected or the task was cancelled externally.
                # Exit gracefully so the stream is properly finalised.
                pass

        return write_events


class ServerSentEventsResponse(Response):
    """
    An Response type that can be used to stream Server-Sent Events to a client.

    Args:
        events_provider: An async generator callable that yields
            :class:`ServerSentEvent` instances.
        status: HTTP status code (default ``200``).
        headers: Optional list of extra response headers.
        max_events: Optional upper bound on the number of events to emit
            before the stream is automatically terminated.
    """

    def __init__(
        self,
        events_provider: EventsProvider,
        status: int = 200,
        headers: list[tuple[bytes, bytes]] | None = None,
        max_events: int | None = None,
    ) -> None:
        if headers is None:
            headers = [(b"Cache-Control", b"no-cache"), (b"Connection", b"Keep-Alive")]
        super().__init__(
            status,
            headers,
            ServerSentEventsContent(events_provider, max_events=max_events),
        )
