"""Password checks, JWT issue/verify, revocation and role enforcement."""
import hashlib
import hmac
import time
import uuid
from dataclasses import dataclass

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import audit, config, db

ROLE_LEVEL = {"guest": 0, "staff": 1, "admin": 2}
BCRYPT_ROUNDS = 12
ALGORITHM = "HS256"
ISSUER = "secure-ai-gateway"
AUDIENCE = "secure-ai-clients"

# Verified when the username is unknown, so response time doesn't reveal valid names.
_DUMMY_HASH = bcrypt.hashpw(b"timing-equalizer", bcrypt.gensalt(BCRYPT_ROUNDS))
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    username: str
    role: str
    jti: str
    exp: int


def client_ip(request: Request) -> str:
    # Caddy overwrites X-Real-IP, and the gateway is reachable only through Caddy.
    return request.headers.get("x-real-ip", "unknown")


def hash_password(password: str) -> str:
    # gensalt() creates a fresh random salt that is stored inside the hash.
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def _check_bcrypt(password: str, stored: bytes) -> bool:
    encoded = password.encode()
    if len(encoded) > 72:  # bcrypt's input limit; never truncate silently
        return False
    return bcrypt.checkpw(encoded, stored)


def _get_user(username: str):
    with db.session() as conn:
        return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def authenticate(username: str, password: str):
    user = _get_user(username)
    if user is None or user["hash_scheme"] != "bcrypt":
        _check_bcrypt(password, _DUMMY_HASH)
        return None
    return user if _check_bcrypt(password, user["password_hash"].encode()) else None


def authenticate_legacy(username: str, password: str):
    """Accept an unsalted MD5 password once, then upgrade it to bcrypt."""
    user = _get_user(username)
    if user is None or user["hash_scheme"] != "md5":
        _check_bcrypt(password, _DUMMY_HASH)
        return None
    candidate = hashlib.md5(password.encode()).hexdigest()
    if not hmac.compare_digest(candidate, user["password_hash"]):
        return None
    with db.session() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, hash_scheme = 'bcrypt' WHERE username = ?",
            (hash_password(password), username),
        )
    return _get_user(username)


def issue_token(user) -> tuple[str, int]:
    now = int(time.time())
    ttl = config.JWT_TTL_MINUTES * 60
    claims = {
        "sub": user["username"], "role": user["role"], "jti": uuid.uuid4().hex,
        "iat": now, "exp": now + ttl, "iss": ISSUER, "aud": AUDIENCE,
    }
    return jwt.encode(claims, config.JWT_SECRET, algorithm=ALGORITHM), ttl


def revoke(principal: Principal) -> None:
    with db.session() as conn:
        conn.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (int(time.time()),))
        conn.execute(
            "INSERT OR IGNORE INTO revoked_tokens VALUES (?, ?)", (principal.jti, principal.exp)
        )


def _is_revoked(jti: str) -> bool:
    with db.session() as conn:
        return conn.execute("SELECT 1 FROM revoked_tokens WHERE jti = ?", (jti,)).fetchone() is not None


def _reject(request: Request, reason: str):
    audit.record("auth", "denied", ip=client_ip(request), path=request.url.path, reason=reason)
    raise HTTPException(401, "Invalid or missing token", headers={"WWW-Authenticate": "Bearer"})


def current_user(
    request: Request, creds: HTTPAuthorizationCredentials | None = Depends(_bearer)
) -> Principal:
    if creds is None:
        _reject(request, "missing_token")
    try:
        # The algorithm is pinned, so alg=none and algorithm-swap tokens fail here.
        claims = jwt.decode(
            creds.credentials, config.JWT_SECRET, algorithms=[ALGORITHM],
            audience=AUDIENCE, issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "jti", "aud", "iss"]},
        )
    except jwt.ExpiredSignatureError:
        _reject(request, "expired_token")
    except jwt.InvalidTokenError as exc:
        _reject(request, f"invalid_token:{type(exc).__name__}")
    if _is_revoked(claims["jti"]):
        _reject(request, "revoked_token")
    user = _get_user(claims["sub"])
    if user is None or user["role"] != claims.get("role"):
        _reject(request, "role_mismatch")
    return Principal(user["username"], user["role"], claims["jti"], claims["exp"])


def require_role(role: str):
    def check(request: Request, principal: Principal = Depends(current_user)) -> Principal:
        if ROLE_LEVEL[principal.role] < ROLE_LEVEL[role]:
            audit.record(
                "authz", "denied", actor=principal.username, role=principal.role,
                ip=client_ip(request), path=request.url.path, required=role,
            )
            raise HTTPException(403, "Insufficient role")
        return principal
    return check
