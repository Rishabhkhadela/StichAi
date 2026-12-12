from typing import Protocol
from uuid import UUID

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPBearer

from .config import Problem


class Identity(Protocol):
    def subject(self, token: str) -> UUID: ...


class SupabaseAuth:
    def __init__(self, cfg):
        self.cfg = cfg
        self.keys = (
            jwt.PyJWKClient(cfg.jwks, timeout=4, lifespan=300) if cfg.jwks else None
        )

    def subject(self, token):
        try:
            if not self.keys or len(token) > 8192:
                raise ValueError
            header = jwt.get_unverified_header(token)
            if header.get("alg") not in ("ES256", "RS256") or not header.get("kid"):
                raise ValueError
            key = self.keys.get_signing_key_from_jwt(token)
            if key.algorithm_name != header["alg"]:
                raise ValueError
            claims = jwt.decode(
                token,
                key.key,
                algorithms=[key.algorithm_name],
                issuer=self.cfg.issuer,
                audience=self.cfg.audience,
                options={"require": ["exp", "iat", "sub", "iss", "aud", "role"]},
            )
            if claims["role"] != "authenticated":
                raise ValueError
            return UUID(claims["sub"])
        except (
            jwt.PyJWTError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            OverflowError,
        ) as exc:
            raise Problem("INVALID_TOKEN", 401) from exc


def subject(request: Request, credentials=Depends(HTTPBearer(auto_error=False))):
    if not credentials:
        raise Problem("AUTHENTICATION_REQUIRED", 401)
    return request.app.state.auth.subject(credentials.credentials)
