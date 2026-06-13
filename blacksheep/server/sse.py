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
    """

    def __init__(
        self,
        events_provider: EventsProvider,
        max_events: int | None = None,
    ):
        super().__init__(
            b"text/event-stream", self.write_events(events_provider, max_events)
        )

    @staticmethod
    def write_events(
        events_provider: EventsProvider,
        max_events: int | None = None,
    ) -> Callable[[], AsyncIterable[bytes]]:
        async def write_events():
            count = 0
            try:
                async for event in events_provider():
                    yield write_sse(event)
                    count += 1
                    if max_events is not None and count >= max_events:
                        # Reached the configured event limit: end the stream so
                        # endless sources (e.g. database CDC) don't run forever.
                        break
            except asyncio.CancelledError:
                # The serving task was cancelled, e.g. because the client
                # disconnected. Stop pulling from the events provider, which may
                # never end on its own, instead of leaving it spinning, and let
                # the cancellation propagate.
                raise

        return write_events


class ServerSentEventsResponse(Response):
    """
    An Response type that can be used to stream Server-Sent Events to a client.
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
            status, headers, ServerSentEventsContent(events_provider, max_events)
        )
