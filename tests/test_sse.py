import asyncio

import pytest

from blacksheep.contents import ServerSentEvent
from blacksheep.server.sse import ServerSentEventsContent, ServerSentEventsResponse


@pytest.mark.asyncio
async def test_server_sent_events_response_streams_events_1():
    # Arrange: create a simple events provider
    async def events_provider():
        yield ServerSentEvent(data={"message": "hello"}, event="greeting", id="1")
        yield ServerSentEvent(data={"message": "world"}, event="greeting", id="2")

    response = ServerSentEventsResponse(events_provider)
    content = response.content
    assert content is not None
    # Collect all bytes from the streamed content
    result = b""
    async for chunk in content.get_parts():  # type: ignore
        result += chunk
    # Check the output contains the expected SSE format
    assert b"id: 1\n" in result
    assert b"event: greeting\n" in result
    assert b'data: {"message":"hello"}\n' in result
    assert b"id: 2\n" in result
    assert b'data: {"message":"world"}\n' in result
    assert content.type == b"text/event-stream"


@pytest.mark.asyncio
async def test_server_sent_events_response_streams_events_2():
    # Arrange: create a simple events provider
    async def events_provider():
        yield ServerSentEvent(data="hello", event="greeting", id="1")
        yield ServerSentEvent(data="world", event="greeting", id="2")

    response = ServerSentEventsResponse(events_provider)
    content = response.content
    assert content is not None
    # Collect all bytes from the streamed content
    result = b""
    async for chunk in content.get_parts():  # type: ignore
        result += chunk
    # Check the output contains the expected SSE format
    assert b"id: 1\n" in result
    assert b"event: greeting\n" in result
    assert b'data: "hello"\n' in result
    assert b"id: 2\n" in result
    assert b'data: "world"\n' in result
    assert content.type == b"text/event-stream"


@pytest.mark.asyncio
async def test_server_sent_events_response_streams_events_3():
    # Arrange: create a simple events provider
    async def events_provider():
        yield ServerSentEvent(data="hello", event="greeting", id="1")
        yield ServerSentEvent(data="world", event="greeting", id="2")

    response = ServerSentEventsResponse(events_provider)
    content = response.content
    assert content is not None
    # Collect all bytes from the streamed content
    result = b""
    async for chunk in content.get_parts():  # type: ignore
        result += chunk
    # Check the output contains the expected SSE format
    assert b"id: 1\n" in result
    assert b"event: greeting\n" in result
    assert b'data: "hello"\n' in result
    assert b"id: 2\n" in result
    assert b'data: "world"\n' in result
    assert content.type == b"text/event-stream"


@pytest.mark.asyncio
async def test_server_sent_events_max_events_limits_endless_stream():
    # An events provider that never stops on its own.
    async def events_provider():
        i = 0
        while True:
            i += 1
            yield ServerSentEvent(data={"n": i}, id=str(i))
            await asyncio.sleep(0)

    content = ServerSentEventsContent(events_provider, max_events=2)

    async def collect():
        result = b""
        async for chunk in content.get_parts():  # type: ignore
            result += chunk
        return result

    # wait_for guards against a hang if the limit were not honored.
    result = await asyncio.wait_for(collect(), timeout=5)

    assert result.count(b"data:") == 2
    assert b"id: 1\n" in result
    assert b"id: 2\n" in result
    assert b"id: 3\n" not in result


@pytest.mark.asyncio
async def test_server_sent_events_stops_on_cancellation():
    started = asyncio.Event()
    release = asyncio.Event()

    async def events_provider():
        yield ServerSentEvent(data="first", id="1")
        started.set()
        # Simulate an endless source waiting for the next event; never released.
        await release.wait()
        yield ServerSentEvent(data="second", id="2")

    content = ServerSentEventsContent(events_provider)
    chunks: list[bytes] = []

    async def consume():
        async for chunk in content.get_parts():  # type: ignore
            chunks.append(chunk)

    task = asyncio.create_task(consume())
    # Wait until the first event has been produced and the provider is blocked.
    await asyncio.wait_for(started.wait(), timeout=5)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    joined = b"".join(chunks)
    assert b'data: "first"' in joined
    assert b'data: "second"' not in joined


@pytest.mark.asyncio
async def test_server_sent_event_comment_is_serialized():
    async def events_provider():
        yield ServerSentEvent(data="hi", id="1", comment="keep-alive")

    content = ServerSentEventsContent(events_provider)
    result = b""
    async for chunk in content.get_parts():  # type: ignore
        result += chunk

    # SSE comment lines use the ": <content>\n" format.
    assert b": keep-alive\n" in result
    assert b'data: "hi"\n' in result
