import time

import httpx
from jose import JWTError, jwt

from app.config import get_settings
from app.core.exceptions import UnauthorizedError

settings = get_settings()

_JWKS_TTL_SECONDS = 600

_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0


async def get_jwks(force: bool = False) -> dict:
    global _jwks_cache, _jwks_fetched_at
    fresh = _jwks_cache is not None and (time.monotonic() - _jwks_fetched_at) < _JWKS_TTL_SECONDS
    if fresh and not force:
        return _jwks_cache

    jwks_url = f"{settings.KEYCLOAK_URL}/realms/{settings.KEYCLOAK_REALM}/protocol/openid-connect/certs"
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(jwks_url)
        resp.raise_for_status()
        _jwks_cache = resp.json()
        _jwks_fetched_at = time.monotonic()
        return _jwks_cache


def clear_jwks_cache():
    global _jwks_cache, _jwks_fetched_at
    _jwks_cache = None
    _jwks_fetched_at = 0.0


def _find_key(jwks: dict, kid: str | None) -> dict | None:
    for key in jwks.get("keys", []):
        if key.get("kid") == kid:
            return key
    return None


async def decode_token(token: str) -> dict:
    try:
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get("kid")

        rsa_key = _find_key(await get_jwks(), kid)
        if rsa_key is None:
            rsa_key = _find_key(await get_jwks(force=True), kid)
        if rsa_key is None:
            raise UnauthorizedError("Unable to find signing key")

        issuer = f"{settings.KEYCLOAK_URL}/realms/{settings.KEYCLOAK_REALM}"

        # Keycloak access tokens carry aud=account (realm default); authorized party
        # (azp) is the OIDC client that obtained the token, which we check below.
        payload = jwt.decode(
            token,
            rsa_key,
            algorithms=["RS256"],
            audience="account",
            issuer=issuer,
        )
        azp = payload.get("azp")
        allowed_clients = {settings.KEYCLOAK_WEB_CLIENT_ID, settings.KEYCLOAK_CLIENT_ID}
        if azp and azp not in allowed_clients:
            raise UnauthorizedError("Token was issued to an unrecognized client")
        return payload

    except JWTError as e:
        raise UnauthorizedError(f"Invalid token: {str(e)}")
    except httpx.HTTPError:
        raise UnauthorizedError("Could not validate credentials (Keycloak unreachable)")
