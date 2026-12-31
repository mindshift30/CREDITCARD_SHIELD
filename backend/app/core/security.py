from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from fastapi import HTTPException
from app.core.config import get_settings

hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_dummy = hasher.hash(token_urlsafe(32))

def now():
    return datetime.now(timezone.utc)

def hash_password(value):
    return hasher.hash(value)

def verify_password(value, encoded):
    try:
        return hasher.verify(encoded or _dummy, value) and bool(encoded)
    except (VerificationError, InvalidHashError):
        if encoded and not encoded.startswith("$argon2"):
            try:
                hasher.verify(_dummy, value)
            except VerificationError:
                pass
        return False

def digest(token):
    return sha256(token.encode()).hexdigest()

def new_token():
    return token_urlsafe(32)

def signing_key():
    secret = get_settings().auth_signing_key
    if secret is None or len(secret.get_secret_value()) < 32:
        raise HTTPException(503, "Authentication is not configured")
    return secret.get_secret_value()

def access_token(user_id, session_id):
    t = now()
    return jwt.encode({"sub": str(user_id), "sid": str(session_id), "iat": t,
                       "exp": t + timedelta(minutes=10), "iss": "cardshield",
                       "aud": "cardshield-api", "kind": "access"}, signing_key(), algorithm="HS256")

def read_access(token):
    try:
        claims = jwt.decode(token, signing_key(), algorithms=["HS256"],issuer="cardshield", audience="cardshield-api",
                            options={"require": ["exp", "iat", "sub", "sid", "kind"]})
        if claims["kind"] != "access":
            raise ValueError()
        return UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Invalid or expired session")
