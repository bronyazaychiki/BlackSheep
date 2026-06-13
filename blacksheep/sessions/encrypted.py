from cryptography.fernet import Fernet, InvalidToken

from blacksheep.settings.json import json_settings

from .abc import Session, SessionSerializer


class EncryptedJSONSerializer(SessionSerializer):
    """
    Serializes and deserializes Session objects using JSON format with
    Fernet encryption.

    Session data is serialized to JSON, encrypted using Fernet (which produces
    URL-safe base64 output), and can be safely stored in cookies without
    exposing the contents to users.

    Supports multiple keys for key rotation: the first key is always used for
    writing, while all keys are tried when reading. This allows new sessions
    to be written with the latest key while still being able to read sessions
    that were written with older keys.

    Args:
        secret_keys: A list of Fernet-compatible secret keys. The first key is
            used for encryption (writing). All keys are tried for decryption
            (reading), enabling seamless key rotation. If not provided, a new
            random key is generated.
    """

    def __init__(self, secret_keys: list[str] | None = None) -> None:
        if not secret_keys:
            secret_keys = [Fernet.generate_key().decode("utf-8")]
        self._fernets = [
            Fernet(k.encode("utf-8") if isinstance(k, str) else k)
            for k in secret_keys
        ]

    def read(self, value: str) -> Session:
        """
        Decrypts and deserializes a session string back into a Session object.

        Tries each configured key in order until one successfully decrypts the
        value. If no key works (e.g., tampered data or unknown key), returns
        an empty Session.
        """
        for fernet in self._fernets:
            try:
                decrypted = fernet.decrypt(value.encode("utf-8"))
                return Session(json_settings.loads(decrypted.decode("utf-8")))
            except (InvalidToken, Exception):
                continue
        return Session()

    def write(self, session: Session) -> str:
        """
        Serializes and encrypts a Session object into a URL-safe base64 string.

        The output is produced by Fernet, which includes the encrypted payload
        along with a timestamp and HMAC signature, all encoded in URL-safe
        base64.
        """
        data = json_settings.dumps(session.to_dict()).encode("utf-8")
        return self._fernets[0].encrypt(data).decode("utf-8")

    def rotate_keys(self, new_keys: list[str]) -> None:
        """
        Rotate encryption keys, prepending new keys while keeping existing
        ones.

        After rotation, the first new key is used for writing. All keys (new
        and old) are tried when reading, so cookies encrypted with previous
        keys remain valid.

        Args:
            new_keys: New Fernet-compatible secret keys to prepend.
        """
        new_fernets = [
            Fernet(k.encode("utf-8") if isinstance(k, str) else k)
            for k in new_keys
        ]
        self._fernets = new_fernets + self._fernets
