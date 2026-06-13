import asyncio
import gzip
from concurrent.futures import Executor
from typing import Awaitable, Callable, Iterable

from blacksheep import Content, Request, Response
from blacksheep.server.application import Application
from blacksheep.server.normalization import ensure_response


class GzipMiddleware:
    """
    The gzip compression middleware for all requests with a body larger than
    the specified minimum size and with the "gzip" encoding in the "Accept-Encoding"
    header. The middleware runs compression asynchronously in a separate executor.

    Parameters
    ----------
    min_size: int
        The minimum size of the response body to compress.
    comp_level: int
        The compression level to use.
    handled_types: Iterable[bytes | None]
        The list of content types to compress.
    executor: Executor
        The executor instance to use for compression. If not specified, a
        default executor is used. If you specify an executor, you are responsible
        for shutting it down.
    """

    handled_types: list[bytes] = [
        b"json",
        b"xml",
        b"yaml",
        b"html",
        b"text/plain",
        b"application/javascript",
        b"text/css",
        b"text/csv",
    ]

    def __init__(
        self,
        min_size: int = 500,
        comp_level: int = 5,
        handled_types: Iterable[bytes] | None = None,
        skip_content_types: Iterable[bytes] | None = None,
        executor: Executor | None = None,
    ):
        self.min_size = min_size
        self._comp_level = self._validate_comp_level(comp_level)
        self._executor = executor

        if handled_types is not None:
            self.handled_types = self._normalize_types(handled_types)

        if skip_content_types is not None:
            self.skip_content_types: list[bytes] = self._normalize_types(
                skip_content_types
            )
        else:
            self.skip_content_types: list[bytes] = []

    @property
    def comp_level(self) -> int:
        return self._comp_level

    @comp_level.setter
    def comp_level(self, value: int) -> None:
        self._comp_level = self._validate_comp_level(value)

    @staticmethod
    def _validate_comp_level(value: int) -> int:
        if not isinstance(value, int) or not (0 <= value <= 9):
            raise ValueError(
                f"comp_level must be an integer between 0 and 9, got {value!r}"
            )
        return value

    def _normalize_types(self, types: Iterable[bytes]) -> list[bytes]:
        """
        Normalizes the types to bytes.
        """
        normalized_types = []
        for _type in types:
            if isinstance(_type, str):
                normalized_types.append(_type.encode("ascii"))
            else:
                normalized_types.append(_type)
        return normalized_types

    def _is_handled_type(self, content_type) -> bool:
        if content_type is None:
            return False
        content_type = content_type.lower()
        return any(_type in content_type for _type in self.handled_types)

    def _is_skipped_type(self, content_type) -> bool:
        if content_type is None:
            return False
        content_type = content_type.lower()
        return any(_type in content_type for _type in self.skip_content_types)

    def should_handle(self, request: Request, response: Response) -> bool:
        """
        Returns True if the response should be compressed.
        """

        def is_handled_encoding() -> bool:
            return b"gzip" in (request.get_first_header(b"accept-encoding") or b"")

        def is_handled_response_content() -> bool:
            if response is None or response.content is None:
                return False

            if response.content.type is None:
                return False

            if self._is_skipped_type(response.content.type):
                return False

            body_pass: bool = (
                response.content.body is not None
                and len(response.content.body) > self.min_size
            )

            content_type_pass: bool = self._is_handled_type(response.content.type)

            return body_pass and content_type_pass

        return is_handled_encoding() and is_handled_response_content()

    async def __call__(
        self, request: Request, handler: Callable[[Request], Awaitable[Response]]
    ) -> Response | None:
        response = ensure_response(await handler(request))

        if response is None or response.content is None:
            return response

        if not self.should_handle(request, response):
            return response

        loop = asyncio.get_running_loop()
        compressed_body = await loop.run_in_executor(
            self._executor,
            gzip.compress,
            response.content.body,
            self.comp_level,
        )

        response.with_content(
            Content(
                content_type=response.content.type,
                data=compressed_body,
            )
        )
        response.add_header(b"content-encoding", b"gzip")
        return response


def use_gzip_compression(
    app: Application,
    handler: GzipMiddleware | None = None,
) -> GzipMiddleware:
    """
    Configures the application to use gzip compression for all responses with gzip
    in accept-encoding header.
    """
    if handler is None:
        handler = GzipMiddleware()

    app.middlewares.append(handler)  # type: ignore

    return handler
