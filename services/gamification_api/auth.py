"""Вход через Keycloak (OIDC): проверка access-токена и роли.

Режимы:
- OIDC_ISSUER задан: каждый запрос к /api/ несёт `Authorization: Bearer <JWT>` от Keycloak.
  Пользователь = preferred_username, роли = realm_access.roles (student, teacher, admin).
  Идентификатор из запроса (?user=, user_id в теле) игнорируется: студент действует только за себя.
- OIDC_ISSUER не задан: сервис работает без входа ТОЛЬКО при явном NIRM_DEV_NO_AUTH=1 (разработка,
  тесты, нагрузочный стенд). Тогда пользователь берётся из запроса, раздел преподавателя закрывается
  TEACHER_TOKEN, если он задан. Без этого флага и без Keycloak все запросы к /api/ получают 401:
  так нельзя случайно выкатить сервис, где опыт начисляется кому угодно без входа.
- POST /events/submission (шина / нагрузочный тест) принимает только заголовок X-Service-Token,
  равный EVENTS_TOKEN. Без EVENTS_TOKEN он открыт лишь в режиме разработки NIRM_DEV_NO_AUTH=1.

Ключи подписи берутся из JWKS Keycloak (OIDC_JWKS_URL, по умолчанию <issuer>/protocol/openid-connect/certs).
Внутри docker-compose адрес JWKS отличается от публичного issuer, поэтому они заданы раздельно.
"""
from __future__ import annotations

import hmac
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache

from fastapi import Header, HTTPException, Query, Request

USER_ID_RE = re.compile(r"^[\w.@-]{1,64}$")
ROLES = ("student", "teacher", "admin")


@dataclass
class Principal:
    user_id: str | None = None
    roles: set[str] = field(default_factory=set)
    name: str = ""
    email: str = ""
    authenticated: bool = False   # True только в режиме Keycloak

    @property
    def is_staff(self) -> bool:
        return bool(self.roles & {"teacher", "admin"})

    @property
    def role(self) -> str:
        return "admin" if "admin" in self.roles else "teacher" if "teacher" in self.roles else "student"


def oidc_enabled() -> bool:
    return bool(os.getenv("OIDC_ISSUER"))


def dev_no_auth() -> bool:
    """Режим разработки без входа: только явным флагом и только без Keycloak."""
    return not oidc_enabled() and os.getenv("NIRM_DEV_NO_AUTH") == "1"


def public_config() -> dict:
    return {
        "auth": "keycloak" if oidc_enabled() else "none" if dev_no_auth() else "off",
        "issuer": os.getenv("OIDC_PUBLIC_ISSUER") or os.getenv("OIDC_ISSUER"),
        "client_id": os.getenv("OIDC_CLIENT_ID", "nirm-web"),
    }


@lru_cache(maxsize=4)
def _jwks_client(url: str):
    import jwt
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600)


def decode_token(token: str) -> dict:
    import jwt
    issuer = os.environ["OIDC_ISSUER"]
    url = os.getenv("OIDC_JWKS_URL") or f"{issuer}/protocol/openid-connect/certs"
    try:
        key = _jwks_client(url).get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=issuer,
                            options={"verify_aud": False, "require": ["exp", "iss", "sub"]})
    except jwt.PyJWTError as e:
        raise HTTPException(401, f"Недействительный токен: {e}") from e
    client = os.getenv("OIDC_CLIENT_ID", "nirm-web")
    if claims.get("azp") and claims["azp"] != client:
        raise HTTPException(401, "Токен выдан другому приложению")
    return claims


def principal_from_claims(claims: dict) -> Principal:
    uid = claims.get("preferred_username") or claims.get("sub")
    if not uid or not USER_ID_RE.match(uid):
        raise HTTPException(401, "Имя пользователя в токене не подходит")
    roles = set(claims.get("realm_access", {}).get("roles", [])) & set(ROLES)
    return Principal(user_id=uid, roles=roles or {"student"}, name=claims.get("name") or uid,
                     email=claims.get("email") or "", authenticated=True)


async def get_principal(request: Request) -> Principal:
    if not oidc_enabled():
        if not dev_no_auth():
            raise HTTPException(401, "Вход не настроен: задайте OIDC_ISSUER (Keycloak) или NIRM_DEV_NO_AUTH=1 для разработки")
        return Principal()
    h = request.headers.get("authorization", "")
    if not h.lower().startswith("bearer "):
        raise HTTPException(401, "Нужен вход")
    return principal_from_claims(decode_token(h[7:].strip()))


def me(p: Principal, claimed: str | None) -> str:
    """Чей это запрос. В режиме Keycloak — всегда владелец токена."""
    if p.authenticated:
        return p.user_id
    if not claimed:
        raise HTTPException(422, "Не указан пользователь (user)")
    return claimed


def can_view(p: Principal, user_id: str) -> None:
    if p.authenticated and user_id != p.user_id and not p.is_staff:
        raise HTTPException(403, "Чужой профиль доступен только преподавателю")


def _dev_token_ok(x_teacher_token: str | None, token: str | None) -> bool:
    expected = os.getenv("TEACHER_TOKEN")
    return not expected or expected in (x_teacher_token, token)


def require_roles(*roles: str):
    async def dep(request: Request, x_teacher_token: str | None = Header(None),
                  token: str | None = Query(None)) -> Principal:
        p = await get_principal(request)
        if p.authenticated:
            if not p.roles & set(roles):
                raise HTTPException(403, "Недостаточно прав")
        elif not _dev_token_ok(x_teacher_token, token):
            raise HTTPException(403, "Раздел доступен только преподавателю")
        return p
    return dep


async def require_service(x_service_token: str | None = Header(None)) -> None:
    """Сервисный вызов (шина событий, нагрузочный тест): заголовок X-Service-Token = EVENTS_TOKEN."""
    expected = os.getenv("EVENTS_TOKEN")
    if expected:
        if not x_service_token or not hmac.compare_digest(x_service_token, expected):
            raise HTTPException(401, "Нужен сервисный токен (X-Service-Token)")
        return
    if not dev_no_auth():
        raise HTTPException(403, "Приём событий закрыт: задайте EVENTS_TOKEN")
