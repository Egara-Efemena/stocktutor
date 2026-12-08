"""Password hashing (bcrypt) and signed, expiring tokens (Section 4.3.1)."""
import base64, hashlib, hmac, json, time
import bcrypt
from . import config


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def _sig(body: str) -> str:
    return _b64(hmac.new(config.SECRET.encode(), body.encode(), hashlib.sha256).digest())


def make_token(uid: int, role: str, hours=None) -> str:
    exp = int(time.time() + 3600 * (config.TOKEN_HOURS if hours is None else hours))
    body = _b64(json.dumps({'uid': uid, 'role': role, 'exp': exp}).encode())
    return body + '.' + _sig(body)


def verify_token(token: str):
    try:
        body, sig = token.split('.')
        if not hmac.compare_digest(sig, _sig(body)):
            return None
        payload = json.loads(_unb64(body))
        return payload if payload['exp'] > time.time() else None
    except Exception:
        return None
