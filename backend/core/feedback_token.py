import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet

from backend.core.config import settings

TOKEN_EXPIRATION_DAYS = 7


# Generate a secure random feedback token
def generate_feedback_token() -> str:

    return secrets.token_urlsafe(32)


# Generate the SHA-256 hash of a token
def hash_feedback_token(token: str) -> str:

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


# Calculate token expiration time
def get_feedback_token_expiration() -> datetime:

    return datetime.now(UTC) + timedelta(
        days=TOKEN_EXPIRATION_DAYS
    )


# Verify token validity and expiration
def verify_feedback_token(
    token: str,
    stored_hash: str,
    expires_at: datetime,
) -> bool:

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
        
    if datetime.now(UTC) >= expires_at:
        return False

    return secrets.compare_digest(
        hash_feedback_token(token),
        stored_hash,
    )

# Initialize the Fernet encryption instance
def _get_fernet() -> Fernet:

    key = settings.feedback_encryption_key.get_secret_value()

    if not key.strip():
        raise ValueError("FEEDBACK_ENCRYPTION_KEY is missing")

    return Fernet(key.encode("utf-8"))


# Encrypt the feedback token for outbox storage
def encrypt_feedback_token(token: str) -> str:

    fernet = _get_fernet()

    encrypted_token = fernet.encrypt(
        token.encode("utf-8")
    )

    return encrypted_token.decode("utf-8")

# Decrypt the feedback token before sending notifications
def decrypt_feedback_token(encrypted_token: str) -> str:

    fernet = _get_fernet()

    token = fernet.decrypt(
        encrypted_token.encode("utf-8")
    )

    return token.decode("utf-8")