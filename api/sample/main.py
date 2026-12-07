# SPDX-License-Identifier: AGPL-3.0-or-later
"""A small FastAPI service that trusts the company's sign-in (LemonLDAP::NG) for who the person is.

    conda install -c conda-forge fastapi uvicorn pyjwt cryptography
    OIDC_ISSUER=https://id.example.jp OIDC_AUDIENCE=api uvicorn main:app --host 127.0.0.1 --port 8400

Every request carries "Authorization: Bearer <access token>", a JWT that
LemonLDAP::NG (the OpenID Connect provider of ninshou/) issued to this API.
The service checks the token's signature with the provider's public keys
(read once from its discovery document and kept), and its issuer, audience
and expiry. No password and no call to the provider on each request. What
the person may do is decided here, from the groups the provider passes.

This is a working example to rebuild, not a verified part. It has not been
run yet in this repository (2026-12-07): the packages are not installed here.
"""
import json
import os
import urllib.request
from functools import lru_cache

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException

ISSUER = os.environ.get("OIDC_ISSUER", "https://id.example.jp")
AUDIENCE = os.environ.get("OIDC_AUDIENCE", "api")

app = FastAPI(title="aiai tools sample API")


@lru_cache(maxsize=1)
def jwks_client() -> jwt.PyJWKClient:
    """The provider's keys, found through its discovery document (read once)."""
    with urllib.request.urlopen(f"{ISSUER}/.well-known/openid-configuration", timeout=5) as r:
        jwks_uri = json.load(r)["jwks_uri"]
    return jwt.PyJWKClient(jwks_uri, cache_keys=True)


def verify_token(authorization: str = Header(default="")) -> dict:
    """Returns the token's claims (sub, groups, ...) of the signed-in person, or 401."""
    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(401, "sign in first")
    try:
        key = jwks_client().get_signing_key_from_jwt(token)
        return jwt.decode(token, key.key, algorithms=["RS256", "ES256"], audience=AUDIENCE, issuer=ISSUER)
    except jwt.PyJWTError:
        raise HTTPException(401, "token not accepted") from None


@app.get("/api/me")
def me(user: dict = Depends(verify_token)):
    """Who am I: only the id and the groups, nothing else."""
    return {"id": user["sub"], "groups": user.get("groups", [])}


@app.get("/api/orders")
def orders(user: dict = Depends(verify_token)):
    """Example: the permission is decided here, per person, before any data.

    Replace the list with a query on the PostgreSQL of dodai/ and a rule
    the company gave you (who may see which orders), written down in the
    specification first.
    """
    if not can_read_orders(user):
        raise HTTPException(403, "not allowed")
    return {"orders": []}


def can_read_orders(user: dict) -> bool:
    """The company's rule goes here, for example a group from slapd. Deny until the rule is written."""
    return False
