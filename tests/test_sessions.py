import time

import pytest
from cryptography.fernet import Fernet

from blacksheep.cookies import parse_cookie
from blacksheep.messages import Request
from blacksheep.server.responses import text
from blacksheep.sessions import EncryptedJSONSerializer, Session, SessionMiddleware
from blacksheep.sessions.cookies import CookieSessionStore
from blacksheep.sessions.json import JSONSerializer
from blacksheep.sessions.memory import InMemorySessionStore
from blacksheep.testing.helpers import get_example_scope
from blacksheep.testing.messages import MockReceive, MockSend


def test_friendly_exception_for_request_without_session():
    request = Request("GET", b"/", None)

    with pytest.raises(TypeError):
        request.session


def test_session_base_methods():
    session = Session()

    assert "foo" not in session

    session["foo"] = "lorem ipsum"

    assert "foo" in session
    assert session["foo"] == "lorem ipsum"

    del session["foo"]

    assert "foo" not in session

    session.set("foo", "lorem ipsum")
    assert session.get("foo") == "lorem ipsum"

    assert session.get("ufo", ...) is ...

    session.update({"a": 1, "b": 2, "c": 3})

    assert session["a"] == 1
    assert session["b"] == 2
    assert session["c"] == 3


@pytest.mark.parametrize(
    "values,expected_len",
    [
        [
            {},
            0,
        ],
        [
            {
                "a": 1,
                "b": 2,
            },
            2,
        ],
        [
            {
                "a": 1,
                "b": 2,
                "c": 3,
            },
            3,
        ],
        [{"a": 1, "b": 2, "c": 3, "d": 4}, 4],
    ],
)
def test_session_length(values, expected_len):
    session = Session(values)
    assert len(session) == expected_len


def test_session_clear():
    session = Session({"a": 1, "b": 2, "c": 3, "d": 4})

    session.clear()
    assert session.modified
    assert len(session) == 0


def test_session_to_dict():
    value = {"a": 1, "b": 2, "c": 3, "d": 4}
    session = Session(value)

    assert session.to_dict() == value
    assert session.to_dict() is not value


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"a": 1},
        {"a": 1, "b": 2},
        {"a": 1, "b": 2, "c": 3},
        {"a": 1, "b": 2, "c": 3, "d": 4},
    ],
)
def test_session_equality(values):
    session = Session(values)

    assert session == session
    assert session == Session(values)
    assert session == values

    values["x"] = True

    assert session != Session(values)
    assert session != values


def test_session_inequality():
    session = Session()
    assert (session == []) is False
    assert (session == "") is False


def test_session_modified():
    session = Session()

    assert session.modified is False

    session["foo"] = "lorem ipsum"

    assert session.modified is True

    session = Session({"foo": "lorem ipsum"})

    assert session.modified is False

    # any set item marks the session as modified,
    # it doesn't matter if the end values are the same
    session["foo"] = "lorem ipsum"

    assert session.modified is True


def test_session_modified_set():
    session = Session()

    assert session.modified is False

    session.set("foo", "lorem ipsum")

    assert session.modified is True


def test_session_modified_del():
    session = Session({"foo": "lorem ipsum"})

    assert session.modified is False

    del session["foo"]

    assert session.modified is True


def test_session_key_error():
    session = Session()

    with pytest.raises(KeyError):
        session["foo"]


@pytest.mark.parametrize(
    "value,session",
    [
        ["{}", Session()],
        ['{"lorem":"ipsum"}', Session({"lorem": "ipsum"})],
        ['{"lorem":"ipsum ✨"}', Session({"lorem": "ipsum ✨"})],
    ],
)
def test_session_json_serializer(value, session):
    serializer = JSONSerializer()

    assert serializer.write(session) == value
    assert serializer.read(value) == session


async def test_session_middleware_basics(app):
    app.use_sessions("LOREM_IPSUM")

    @app.router.get("/")
    def home(request: Request):
        session = request.session

        assert isinstance(session, Session)
        session["foo"] = "Some value"

        return text("Hello, World")

    @app.router.get("/second")
    def second(request: Request):
        session = request.session

        assert "foo" in session
        assert session["foo"] == "Some value"

        return text("Hello, World")

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_single(b"Set-Cookie")
    assert session_set_cookie is not None

    cookie = parse_cookie(session_set_cookie)

    await app(
        get_example_scope("GET", "/second", {"cookie": f"session={cookie.value}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_first(b"Set-Cookie")
    assert session_set_cookie is None


async def test_session_middleware_use_method(app):
    app.use_sessions("LOREM_IPSUM")

    @app.router.get("/")
    def home(request: Request):
        session = request.session

        assert isinstance(session, Session)
        session["foo"] = "Some value"

        return text("Hello, World")

    @app.router.get("/second")
    def second(request: Request):
        session = request.session

        assert "foo" in session
        assert session["foo"] == "Some value"

        return text("Hello, World")

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_single(b"Set-Cookie")
    assert session_set_cookie is not None

    cookie = parse_cookie(session_set_cookie)

    await app(
        get_example_scope("GET", "/second", {"cookie": f"session={cookie.value}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_first(b"Set-Cookie")
    assert session_set_cookie is None


async def test_session_middleware_in_memory_store(app):
    """
    Test the other way to configure sessions, using a specific SessionStore.
    """
    app.use_sessions(InMemorySessionStore())

    @app.router.get("/")
    def home(request: Request):
        session = request.session

        assert isinstance(session, Session)
        session["foo"] = "Some value"

        return text("Hello, World")

    @app.router.get("/second")
    def second(request: Request):
        session = request.session

        assert "foo" in session
        assert session["foo"] == "Some value"

        return text("Hello, World")

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_single(b"Set-Cookie")
    assert session_set_cookie is not None

    cookie = parse_cookie(session_set_cookie)

    await app(
        get_example_scope("GET", "/second", {"cookie": f"session={cookie.value}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_first(b"Set-Cookie")
    assert session_set_cookie is None


async def test_session_middleware_handling_of_invalid_signature(app):
    app.use_sessions("LOREM_IPSUM")

    @app.router.get("/")
    def home(request: Request):
        session = request.session

        assert isinstance(session, Session)
        assert len(session) == 0
        assert "user_id" not in session

        return text("Hello, World")

    await app.start()

    # arrange invalid session cookie
    impostor_middleware = CookieSessionStore("DOLOR_SIT_AMET")

    forged_cookie = impostor_middleware._write_session(Session({"user_id": "hahaha"}))

    await app(
        get_example_scope("GET", "/", {"cookie": f"session={forged_cookie}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200


async def test_session_middleware_handling_of_expired_signature(app):
    app.use_sessions("LOREM_IPSUM", session_max_age=1)

    @app.router.get("/")
    def home(request: Request):
        session = request.session

        assert isinstance(session, Session)
        session["foo"] = "Some value"

        return text("Hello, World")

    @app.router.get("/second")
    def second(request: Request):
        session = request.session

        assert "foo" not in session

        return text("Hello, World")

    await app.start()

    await app(
        get_example_scope(
            "GET",
            "/",
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_single(b"Set-Cookie")
    assert session_set_cookie is not None

    cookie = parse_cookie(session_set_cookie)

    time.sleep(2)

    await app(
        get_example_scope("GET", "/second", {"cookie": f"session={cookie.value}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_first(b"Set-Cookie")
    assert session_set_cookie is None


def test_exception_for_invalid_max_age():
    with pytest.raises(ValueError):
        CookieSessionStore("example", session_max_age=0)

    with pytest.raises(ValueError):
        CookieSessionStore("example", session_max_age=-10)


# ---------------------------------------------------------------------------
# EncryptedJSONSerializer tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"a": 1},
        {"user": "alice", "role": "admin"},
        {"nested": {"list": [1, 2, 3], "flag": True}},
        {"unicode": "你好世界 ✨"},
    ],
)
def test_encrypted_json_serializer_round_trip(values):
    """Session data survives an encrypt → decrypt round trip."""
    serializer = EncryptedJSONSerializer()
    session = Session(values)

    ciphertext = serializer.write(session)
    restored = serializer.read(ciphertext)

    assert restored == session


def test_encrypted_json_serializer_ciphertext_is_not_plaintext():
    """The serialized value must not contain the raw JSON payload."""
    serializer = EncryptedJSONSerializer()
    session = Session({"secret_token": "super-secret-value-12345"})

    ciphertext = serializer.write(session)

    # The raw secret must not appear anywhere in the ciphertext.
    assert "super-secret-value-12345" not in ciphertext
    assert "secret_token" not in ciphertext


def test_encrypted_json_serializer_tampered_data_returns_empty_session():
    """Tampered ciphertext should yield an empty session, not raise."""
    serializer = EncryptedJSONSerializer()
    session = Session({"user": "alice"})

    ciphertext = serializer.write(session)
    # Flip some characters in the ciphertext.
    tampered = ciphertext[:-4] + "XXXX"

    restored = serializer.read(tampered)
    assert restored == Session()


def test_encrypted_json_serializer_wrong_key_returns_empty_session():
    """A different key should not be able to decrypt the session."""
    key_a = Fernet.generate_key().decode("utf-8")
    key_b = Fernet.generate_key().decode("utf-8")

    serializer_a = EncryptedJSONSerializer([key_a])
    serializer_b = EncryptedJSONSerializer([key_b])

    session = Session({"user": "alice"})
    ciphertext = serializer_a.write(session)

    restored = serializer_b.read(ciphertext)
    assert restored == Session()


def test_encrypted_json_serializer_generates_key_by_default():
    """When no keys are provided, a random key is generated automatically."""
    serializer = EncryptedJSONSerializer()
    session = Session({"foo": "bar"})

    ciphertext = serializer.write(session)
    restored = serializer.read(ciphertext)
    assert restored == session


def test_encrypted_json_serializer_key_rotation():
    """
    After rotating keys, old ciphertexts remain readable and new ciphertexts
    are encrypted with the new key.
    """
    old_key = Fernet.generate_key().decode("utf-8")
    new_key = Fernet.generate_key().decode("utf-8")

    serializer = EncryptedJSONSerializer([old_key])

    # Write a session with the old key.
    old_session = Session({"user": "alice", "role": "viewer"})
    old_ciphertext = serializer.write(old_session)

    # Rotate in the new key.
    serializer.rotate_keys([new_key])

    # The old ciphertext should still be readable.
    restored_old = serializer.read(old_ciphertext)
    assert restored_old == old_session

    # New writes use the new key.
    new_session = Session({"user": "bob", "role": "editor"})
    new_ciphertext = serializer.write(new_session)

    # A serializer that only knows the new key can read the new ciphertext.
    new_only_serializer = EncryptedJSONSerializer([new_key])
    restored_new = new_only_serializer.read(new_ciphertext)
    assert restored_new == new_session

    # But it cannot read the old ciphertext.
    assert new_only_serializer.read(old_ciphertext) == Session()


def test_encrypted_json_serializer_multiple_rotation():
    """Key rotation can be performed multiple times, all old keys remain valid."""
    key1 = Fernet.generate_key().decode("utf-8")
    key2 = Fernet.generate_key().decode("utf-8")
    key3 = Fernet.generate_key().decode("utf-8")

    serializer = EncryptedJSONSerializer([key1])

    # Write with key1.
    s1 = Session({"gen": 1})
    c1 = serializer.write(s1)

    serializer.rotate_keys([key2])
    s2 = Session({"gen": 2})
    c2 = serializer.write(s2)

    serializer.rotate_keys([key3])
    s3 = Session({"gen": 3})
    c3 = serializer.write(s3)

    # All three ciphertexts should be readable.
    assert serializer.read(c1) == s1
    assert serializer.read(c2) == s2
    assert serializer.read(c3) == s3


# ---------------------------------------------------------------------------
# CookieSessionStore with EncryptedJSONSerializer tests
# ---------------------------------------------------------------------------


def test_cookie_session_store_encrypted_serializer_no_secret_key():
    """CookieSessionStore can be created without a secret key when using
    EncryptedJSONSerializer."""
    serializer = EncryptedJSONSerializer()
    store = CookieSessionStore(serializer=serializer)
    assert store._uses_encryption is True


def test_cookie_session_store_requires_secret_key_for_plain_serializer():
    """CookieSessionStore raises ValueError when no secret key is given and the
    serializer is not encrypted."""
    with pytest.raises(ValueError, match="secret_key is required"):
        CookieSessionStore(serializer=JSONSerializer())


async def test_cookie_session_store_encrypted_round_trip():
    """Full round-trip: write encrypted cookie, read it back."""
    serializer = EncryptedJSONSerializer()
    store = CookieSessionStore(serializer=serializer)

    session = Session({"user": "alice", "items": [1, 2, 3]})
    cookie_value = store._write_session(session)

    # The cookie value should not contain plaintext.
    assert "alice" not in cookie_value

    restored = store._try_read_session(cookie_value)
    assert restored == session


async def test_cookie_session_store_encrypted_load_save(app):
    """Integration test: encrypted session survives a request-response cycle."""
    serializer = EncryptedJSONSerializer()
    store = CookieSessionStore(serializer=serializer)
    app.use_sessions(store)

    @app.router.get("/set")
    def set_session(request: Request):
        session = request.session
        session["user"] = "alice"
        session["count"] = 42
        return text("OK")

    @app.router.get("/get")
    def get_session(request: Request):
        session = request.session
        assert session["user"] == "alice"
        assert session["count"] == 42
        return text("OK")

    await app.start()

    # First request: set session values.
    await app(
        get_example_scope("GET", "/set"),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    session_set_cookie = response.headers.get_single(b"Set-Cookie")
    assert session_set_cookie is not None
    cookie = parse_cookie(session_set_cookie)

    # The cookie value should not contain plaintext secrets.
    assert "alice" not in cookie.value

    # Second request: read session values back.
    await app(
        get_example_scope("GET", "/get", {"cookie": f"session={cookie.value}"}),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200


# ---------------------------------------------------------------------------
# SessionMiddleware tests (cookie_name, rotate_secret_keys)
# ---------------------------------------------------------------------------


def test_session_middleware_cookie_name_overrides_store():
    """When cookie_name is given, it overrides the store's cookie name."""
    serializer = EncryptedJSONSerializer()
    store = CookieSessionStore(serializer=serializer, session_cookie="old_name")

    assert store._session_cookie == "old_name"

    SessionMiddleware(store, cookie_name="my_session")

    assert store._session_cookie == "my_session"


def test_session_middleware_preserves_store_cookie_name_by_default():
    """When cookie_name is not provided, the store's cookie name is preserved."""
    serializer = EncryptedJSONSerializer()
    store = CookieSessionStore(serializer=serializer, session_cookie="custom_name")

    SessionMiddleware(store)

    assert store._session_cookie == "custom_name"


def test_session_middleware_rotate_secret_keys():
    """rotate_secret_keys delegates to the serializer's rotate_keys method."""
    old_key = Fernet.generate_key().decode("utf-8")
    new_key = Fernet.generate_key().decode("utf-8")

    serializer = EncryptedJSONSerializer([old_key])
    store = CookieSessionStore(serializer=serializer)
    middleware = SessionMiddleware(store)

    # Write a session with the old key.
    session = Session({"user": "alice"})
    old_ciphertext = store._write_session(session)

    # Rotate keys via middleware.
    middleware.rotate_secret_keys([new_key])

    # Old ciphertext should still be readable.
    restored = store._try_read_session(old_ciphertext)
    assert restored == session

    # New writes should use the new key.
    new_session = Session({"user": "bob"})
    new_ciphertext = store._write_session(new_session)

    # A store with only the new key can read the new ciphertext.
    new_serializer = EncryptedJSONSerializer([new_key])
    new_store = CookieSessionStore(serializer=new_serializer)
    assert new_store._try_read_session(new_ciphertext) == new_session

    # But cannot read the old ciphertext.
    assert new_store._try_read_session(old_ciphertext) == Session()


def test_session_middleware_rotate_secret_keys_noop_for_non_encrypted():
    """rotate_secret_keys is a no-op when the store doesn't use encryption."""
    store = CookieSessionStore("some-secret-key")
    middleware = SessionMiddleware(store)

    # Should not raise.
    middleware.rotate_secret_keys(["new-key"])


async def test_session_middleware_encrypted_integration(app):
    """Full integration: encrypted sessions with key rotation via middleware."""
    old_key = Fernet.generate_key().decode("utf-8")
    new_key = Fernet.generate_key().decode("utf-8")

    serializer = EncryptedJSONSerializer([old_key])
    store = CookieSessionStore(serializer=serializer)
    middleware = SessionMiddleware(store, cookie_name="encrypted_session")

    app.middlewares.append(middleware)

    @app.router.get("/login")
    def login(request: Request):
        session = request.session
        session["user"] = "alice"
        return text("logged in")

    @app.router.get("/profile")
    def profile(request: Request):
        session = request.session
        user = session.get("user", "anonymous")
        return text(f"hello {user}")

    await app.start()

    # Login - sets session cookie.
    await app(
        get_example_scope("GET", "/login"),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    set_cookie_header = response.headers.get_single(b"Set-Cookie")
    assert set_cookie_header is not None
    cookie = parse_cookie(set_cookie_header)

    # Verify the cookie name is the custom one.
    assert cookie.name == "encrypted_session"

    # Access profile with the session cookie.
    await app(
        get_example_scope(
            "GET",
            "/profile",
            {"cookie": f"encrypted_session={cookie.value}"},
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200

    # Rotate keys.
    middleware.rotate_secret_keys([new_key])

    # Old cookie should still work (old key retained for reading).
    await app(
        get_example_scope(
            "GET",
            "/profile",
            {"cookie": f"encrypted_session={cookie.value}"},
        ),
        MockReceive(),
        MockSend(),
    )

    response = app.response
    assert response.status == 200
