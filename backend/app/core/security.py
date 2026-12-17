"""Password hashing and JWT token utilities."""

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import secrets
import socket
from typing import Any
from urllib.parse import urlparse
import uuid

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    """Derive a 32-byte URL-safe Fernet key from CREDENTIALS_ENCRYPTION_KEY (or JWT_SECRET_KEY fallback)."""
    settings = get_settings()
    secret = settings.CREDENTIALS_ENCRYPTION_KEY.strip() or settings.JWT_SECRET_KEY
    digest = hashlib.sha256(secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_credentials(plaintext_json: str) -> str:
    """Encrypt cloud provider credentials at rest using Fernet (AES + HMAC)."""
    return _get_fernet().encrypt(plaintext_json.encode("utf-8")).decode("utf-8")


def decrypt_credentials(ciphertext: str) -> str:
    """Decrypt stored cloud provider credentials."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt stored credentials") from exc


def generate_node_api_key() -> str:
    """Generate a high-entropy per-node API key."""
    return f"csn_{secrets.token_urlsafe(32)}"


def hash_node_api_key(api_key: str) -> str:
    """Hash a node API key with SHA-256 for storage at rest."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def verify_node_api_key(api_key: str, stored_hash: str) -> bool:
    """Constant-time verification of a node API key against its stored hash."""
    return hmac.compare_digest(hash_node_api_key(api_key), stored_hash)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


def _create_token(subject: str, token_type: str, expires_delta: timedelta, extra: dict[str, Any] | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + expires_delta,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(user_id: str, role: str) -> str:
    settings = get_settings()
    return _create_token(
        subject=user_id,
        token_type="access",
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        extra={"role": role},
    )


def create_refresh_token(user_id: str, role: str) -> str:
    settings = get_settings()
    return _create_token(
        subject=user_id,
        token_type="refresh",
        expires_delta=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        extra={"role": role},
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT token. Raises InvalidTokenError if invalid."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except InvalidTokenError as exc:
        raise exc


_FORBIDDEN_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "0.0.0.0",
    "metadata.google.internal",
    "metadata",
}


def _is_blocked_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_url(url: str) -> str:
    """Validate that an external monitoring URL uses http(s) and does not target localhost/private/metadata IPs (SSRF guard)."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("URL must use http or https scheme")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise ValueError("URL must include a valid hostname")
    if host in _FORBIDDEN_HOSTS or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError(f"Blocked internal/localhost hostname: {host}")

    try:
        if _is_blocked_ip(host):
            raise ValueError(f"Blocked private or loopback IP address: {host}")
        return cleaned
    except ValueError as exc:
        if "Blocked private" in str(exc):
            raise

    # If hostname resolves via DNS, ensure none of the resolved IPs are private/loopback/link-local
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        for info in infos:
            addr = info[4][0]
            if _is_blocked_ip(addr):
                raise ValueError(f"Hostname '{host}' resolves to blocked internal IP '{addr}'")
    except socket.gaierror:
        # Unresolvable external hostname (e.g. offline test or transient DNS) is allowed at registration;
        # probe_node will record DNS failure when probing.
        pass

    return cleaned
