import gzip

import pytest

from blacksheep import Content, Response
from blacksheep.server.compression import GzipMiddleware
from blacksheep.testing.helpers import get_example_scope
from blacksheep.testing.messages import MockReceive, MockSend


@pytest.mark.parametrize(
    "comp_level",
    range(0, 10),
)
async def test_gzip_output(app, comp_level):
    return_value = (
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do "
        "eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim "
        "veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo "
        "consequat. Duis aute irure dolor in reprehenderit in voluptate velit esse cillum "
        "dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, "
        "sunt in culpa qui officia deserunt mollit anim id est laborum."
    )

    @app.router.get("/")
    async def home():
        return return_value

    app.middlewares.append(GzipMiddleware(min_size=0, comp_level=comp_level))

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    # Assert that the response is gzip-compressed
    assert response.headers.get_single(b"content-encoding") == b"gzip"
    # Assert that decompressing yields the original string
    assert gzip.decompress(response.content.body) == return_value.encode("ascii")
    # Optionally, assert that compression reduces size for levels > 0
    if comp_level > 0:
        assert response.content.length < len(return_value.encode("ascii"))


async def test_skip_gzip_small_output(app):
    @app.router.get("/")
    async def home():
        return "Hello, World"

    app.middlewares.append(GzipMiddleware(min_size=16))

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    assert response.content.body == b"Hello, World"
    assert response.content.length == 12
    with pytest.raises(ValueError):
        assert response.headers.get_single(b"content-encoding")


async def test_skip_gzip_output_without_header(app):
    @app.router.get("/")
    async def home():
        return "Hello, World"

    app.middlewares.append(GzipMiddleware(min_size=0))

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
            accept_encoding=b"deflate",
        ),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    assert response.content.body == b"Hello, World"
    assert response.content.length == 12
    with pytest.raises(ValueError):
        assert response.headers.get_single(b"content-encoding")


async def test_skip_gzip_output_for_unhandled_type(app):
    @app.router.get("/")
    async def home():
        return "Hello, World"

    app.middlewares.append(GzipMiddleware(min_size=0, handled_types=[b"text/html"]))

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
            accept_encoding=b"deflate",
        ),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    assert response.content.length == 12
    assert response.content.body == b"Hello, World"
    with pytest.raises(ValueError):
        assert response.headers.get_single(b"content-encoding")


# ------------------------------------------------------------------ #
# Tests for skip_content_types, comp_level setter, and None type fix
# ------------------------------------------------------------------ #


async def test_skip_content_types_overrides_handled_types(app):
    """
    When a content type is listed in both `handled_types` and `skip_content_types`,
    `skip_content_types` wins: the response must NOT be compressed.
    """

    @app.router.get("/")
    async def home():
        return "Hello, World"  # default content-type is text/plain

    app.middlewares.append(
        GzipMiddleware(
            min_size=0,
            handled_types=[b"text/plain"],
            skip_content_types=[b"text/plain"],
        )
    )

    await app.start()

    await app(
        get_example_scope("GET", "/", accept_encoding=b"gzip"),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    # Body must be uncompressed
    assert response.content.body == b"Hello, World"
    with pytest.raises(ValueError):
        response.headers.get_single(b"content-encoding")


async def test_skip_content_types_does_not_affect_other_types(app):
    """
    Only the skipped type is excluded; other handled types are still compressed.
    """

    @app.router.get("/")
    async def home():
        return Response(
            200,
            content=Content(
                b"text/html",
                b"<html>Hello, World</html>",
            ),
        )

    app.middlewares.append(
        GzipMiddleware(
            min_size=0,
            handled_types=[b"text/plain", b"text/html"],
            skip_content_types=[b"text/plain"],
        )
    )

    await app.start()

    await app(
        get_example_scope("GET", "/", accept_encoding=b"gzip"),
        MockReceive([]),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
    # Body must be gzip-compressed
    assert response.headers.get_single(b"content-encoding") == b"gzip"


def test_comp_level_property_setter_valid():
    """comp_level can be changed at runtime within 0-9."""
    mw = GzipMiddleware(comp_level=5)
    assert mw.comp_level == 5

    mw.comp_level = 9
    assert mw.comp_level == 9

    mw.comp_level = 0
    assert mw.comp_level == 0


def test_comp_level_property_setter_invalid():
    """Setting comp_level outside 0-9 raises ValueError."""
    mw = GzipMiddleware(comp_level=5)

    with pytest.raises(ValueError):
        mw.comp_level = -1

    with pytest.raises(ValueError):
        mw.comp_level = 10

    with pytest.raises(ValueError):
        mw.comp_level = "fast"  # type: ignore[assignment]


def test_comp_level_init_validation():
    """Invalid comp_level passed to __init__ also raises ValueError."""
    with pytest.raises(ValueError):
        GzipMiddleware(comp_level=10)

    with pytest.raises(ValueError):
        GzipMiddleware(comp_level=-1)


async def test_should_handle_none_content_type_does_not_crash():
    """
    When `response.content.type` is None the middleware must return False
    (skip compression) instead of crashing with AttributeError.
    """
    mw = GzipMiddleware(min_size=0)

    from blacksheep import Request

    request = Request("GET", b"/", [(b"accept-encoding", b"gzip")])

    response = Response(200)
    response.with_content(Content(None, b"some body data"))  # type: ignore[arg-type]

    # Must not raise; must return False
    assert mw.should_handle(request, response) is False
