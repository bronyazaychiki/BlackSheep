from typing import Awaitable, Callable

from blacksheep.messages import Request, Response
from blacksheep.sessions.abc import Session, SessionSerializer, SessionStore
from blacksheep.sessions.encrypted import EncryptedJSONSerializer

__all__ = [
    "EncryptedJSONSerializer",
    "Session",
    "SessionMiddleware",
    "SessionStore",
    "SessionSerializer",
]


class SessionMiddleware:
    """
    Middleware for managing user sessions in a BlackSheep application.

    This middleware loads the session from the provided session store at the beginning
    of the request, attaches it to the request object, and saves the session back to
    the store if it was modified during request processing.

    Args:
        store (SessionStore): The session store used to load and save session data.
        cookie_name (str, optional): Name of the session cookie. When provided, it
            overrides the cookie name configured on the underlying store (if the
            store exposes a ``_session_cookie`` attribute). When not provided, the
            store's existing cookie name is preserved.

    Usage:
        Add this middleware to your application to enable session support.
    """

    def __init__(
        self, store: SessionStore, *, cookie_name: str | None = None
    ) -> None:
        self._store = store
        self._cookie_name = cookie_name
        # Propagate the cookie name to the underlying store if it supports it
        # and the caller explicitly provided a value.
        if cookie_name is not None and hasattr(store, "_session_cookie"):
            store._session_cookie = cookie_name

    async def __call__(
        self, request: Request, handler: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        session = await self._store.load(request)
        request.session = session
        response = await handler(request)
        if session.modified:
            await self._store.save(request, response, session)
        return response

    def rotate_secret_keys(self, new_secret_keys: list[str]) -> None:
        """
        Rotate the encryption keys used by the underlying session serializer.

        New sessions will be written using the first new key, while cookies
        encrypted with any of the previous keys remain readable (the old keys
        are retained for decryption only).

        This method only has an effect when the underlying store uses an
        ``EncryptedJSONSerializer``. If the serializer does not support key
        rotation, this method is a no-op.

        Args:
            new_secret_keys: A list of new Fernet-compatible secret keys to
                prepend to the existing key chain.
        """
        serializer = getattr(self._store, "_serializer", None)
        if isinstance(serializer, EncryptedJSONSerializer):
            serializer.rotate_keys(new_secret_keys)
