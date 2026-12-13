from __future__ import annotations

import logging
import threading
import time

import jwt
import requests
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.algorithms import OKPAlgorithm

from app.config import get_settings


logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(
    scheme_name="ManifoldJWT",
    description=(
        "Token JWT emitido pelo Manifold API "
        "para autenticação entre serviços."
    ),
    auto_error=False,
)


class JwtAuthenticationError(Exception):
    """Erro interno de validação de autenticação JWT."""


def _load_jwks() -> dict:
    """
    Obtém o JWKS público do Manifold.
    """

    settings = get_settings()

    try:
        response = requests.get(
            settings.manifold_jwks_url,
            timeout=5,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise JwtAuthenticationError(
            "Não foi possível consultar o JWKS do Manifold."
        ) from exc

    try:
        data = response.json()
    except ValueError as exc:
        raise JwtAuthenticationError(
            "A resposta do JWKS do Manifold não contém JSON válido."
        ) from exc

    if not isinstance(data, dict):
        raise JwtAuthenticationError(
            "A resposta do JWKS do Manifold possui formato inválido."
        )

    keys = data.get("keys")

    if not isinstance(keys, list):
        raise JwtAuthenticationError(
            "A resposta do JWKS não contém uma lista de chaves."
        )

    return data


class JwksCache:
    """
    Chaves públicas do Manifold (JWKS) em memória.

    A busca do JWKS passa pelo próprio Manifold, que pode estar no meio da
    cadeia que trouxe o token (manifold → composition-engine). Por isso:

    - as chaves valem 24 h;
    - kid desconhecido (chave nova gerada no admin do Manifold) força uma
      nova busca, no máximo uma a cada 30 s;
    - se a busca falhar e já houver chaves, elas continuam valendo e a
      próxima tentativa fica para daqui a 60 s;
    - vencido o prazo, uma thread busca e as outras seguem com as atuais;
    - `warm_up()` busca ao iniciar a aplicação.
    """

    CACHE_TTL_SECONDS = 24 * 60 * 60
    REFRESH_MIN_INTERVAL_SECONDS = 30
    RETRY_SECONDS = 60
    LOCK_TIMEOUT_SECONDS = 6

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._keys: dict[str, dict] | None = None
        self._expires_at = 0.0
        self._last_forced: float | None = None
        self._lock = threading.Lock()

    def get_key(self, kid: str) -> dict | None:
        keys = self._keys
        if keys is None or self._clock() >= self._expires_at:
            keys = self._refresh(force=False)
        if kid in keys:
            return keys[kid]
        return self._refresh(force=True).get(kid)

    def warm_up(self) -> None:
        try:
            self._refresh(force=False)
        except Exception as exc:  # noqa: BLE001 - sem Manifold no ar, fica para o primeiro token
            logger.warning("JWKS não carregado ao iniciar (%s); nova tentativa no primeiro token.", exc)

    def clear(self) -> None:
        with self._lock:
            self._keys = None
            self._expires_at = 0.0
            self._last_forced = None

    def _refresh(self, *, force: bool) -> dict[str, dict]:
        if self._keys is None or force:
            acquired = self._lock.acquire(timeout=self.LOCK_TIMEOUT_SECONDS)
        else:
            acquired = self._lock.acquire(blocking=False)
        if not acquired:
            if self._keys is None:
                raise JwtAuthenticationError("Busca do JWKS em andamento demorou demais.")
            return self._keys
        try:
            now = self._clock()
            if self._keys is not None:
                if not force and now < self._expires_at:
                    return self._keys
                recent = (
                    self._last_forced is not None
                    and now - self._last_forced < self.REFRESH_MIN_INTERVAL_SECONDS
                )
                if force and recent:
                    return self._keys
            if force:
                self._last_forced = now
            try:
                jwks = _load_jwks()
            except JwtAuthenticationError as exc:
                if self._keys is None:
                    raise
                logger.warning("JWKS indisponível (%s); seguindo com as chaves em cache.", exc)
                self._expires_at = now + self.RETRY_SECONDS
                return self._keys
            self._keys = {
                jwk["kid"]: jwk
                for jwk in jwks["keys"]
                if isinstance(jwk, dict) and isinstance(jwk.get("kid"), str) and jwk["kid"]
            }
            self._expires_at = now + self.CACHE_TTL_SECONDS
            return self._keys
        finally:
            self._lock.release()


jwks_cache = JwksCache()


def warm_up_jwks_in_background() -> None:
    """Busca as chaves numa thread, sem atrasar o início da aplicação."""
    threading.Thread(target=jwks_cache.warm_up, name="jwks-warm-up", daemon=True).start()


def _get_token_header(token: str) -> dict:
    """
    Lê o header do JWT sem validar o conteúdo do token.

    A validação criptográfica ocorre posteriormente.
    """

    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise JwtAuthenticationError(
            "O header do JWT é inválido."
        ) from exc

    if not isinstance(header, dict):
        raise JwtAuthenticationError(
            "O header do JWT possui formato inválido."
        )

    algorithm = header.get("alg")

    if algorithm != "EdDSA":
        raise JwtAuthenticationError(
            "O algoritmo do JWT não é suportado."
        )

    kid = header.get("kid")

    if not isinstance(kid, str) or not kid:
        raise JwtAuthenticationError(
            "O JWT não possui kid."
        )

    return header


def _get_jwk_for_token(token: str) -> dict:
    """
    Localiza no JWKS a chave pública correspondente ao kid do JWT.
    """

    header = _get_token_header(token)

    jwk = jwks_cache.get_key(header["kid"])

    if jwk is not None:
        return jwk

    raise JwtAuthenticationError(
        "A chave pública do JWT não foi encontrada no JWKS."
    )


def _get_public_key(token: str):
    """
    Constrói a chave pública Ed25519 a partir do JWK.
    """

    jwk = _get_jwk_for_token(token)

    if jwk.get("kty") != "OKP":
        raise JwtAuthenticationError(
            "O tipo da chave pública não é suportado."
        )

    if jwk.get("crv") != "Ed25519":
        raise JwtAuthenticationError(
            "A curva da chave pública não é suportada."
        )

    if jwk.get("alg") != "EdDSA":
        raise JwtAuthenticationError(
            "O algoritmo da chave pública não é suportado."
        )

    try:
        public_key = OKPAlgorithm.from_jwk(
            {
                "kty": "OKP",
                "crv": "Ed25519",
                "x": jwk["x"],
            }
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise JwtAuthenticationError(
            "A chave pública JWK é inválida."
        ) from exc

    return public_key


def _decode_token(token: str) -> dict:
    """
    Valida criptograficamente o JWT emitido pelo Manifold.

    São validados:

    - assinatura Ed25519;
    - algoritmo EdDSA;
    - issuer;
    - audience;
    - expiração;
    - estrutura básica do subject;
    - presença do scope.
    """

    settings = get_settings()

    public_key = _get_public_key(token)

    try:
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["EdDSA"],
            audience=settings.manifold_jwt_audience,
            issuer=settings.manifold_jwt_issuer,
            options={
                "require": [
                    "iss",
                    "sub",
                    "aud",
                    "scope",
                    "iat",
                    "exp",
                    "jti",
                ],
            },
        )
    except jwt.ExpiredSignatureError as exc:
        raise JwtAuthenticationError(
            "O JWT expirou."
        ) from exc
    except jwt.InvalidIssuerError as exc:
        raise JwtAuthenticationError(
            "O issuer do JWT é inválido."
        ) from exc
    except jwt.InvalidAudienceError as exc:
        raise JwtAuthenticationError(
            "O audience do JWT é inválido."
        ) from exc
    except jwt.InvalidSignatureError as exc:
        raise JwtAuthenticationError(
            "A assinatura do JWT é inválida."
        ) from exc
    except jwt.MissingRequiredClaimError as exc:
        raise JwtAuthenticationError(
            f"O JWT não contém o claim obrigatório: {exc.claim}."
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise JwtAuthenticationError(
            "O JWT é inválido."
        ) from exc

    subject = payload.get("sub")

    if not isinstance(subject, str) or not subject:
        raise JwtAuthenticationError(
            "O subject do JWT é inválido."
        )

    # "user:<id>": usuário logado no Manifold; "service:<id>": serviço
    # com credencial (por exemplo, o pricebook-engine pedindo a
    # validação das composições). Audience e scope continuam exigidos.
    if not any(
        subject.startswith(prefix) and len(subject) > len(prefix)
        for prefix in ("user:", "service:")
    ):
        raise JwtAuthenticationError(
            "O subject do JWT não possui o formato esperado."
        )

    scopes = payload.get("scope")

    if not isinstance(scopes, list):
        raise JwtAuthenticationError(
            "O scope do JWT deve ser uma lista."
        )

    if any(
        not isinstance(scope, str) or not scope
        for scope in scopes
    ):
        raise JwtAuthenticationError(
            "O JWT contém scopes inválidos."
        )

    return payload


def require_jwt(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
) -> dict:
    """
    Autentica uma requisição utilizando JWT emitido pelo Manifold.

    Retorna o payload validado para que dependências ou endpoints
    possam utilizar as informações de identidade e autorização.
    """

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication scheme",
            headers={
                "WWW-Authenticate": "Bearer",
            },
        )

    try:
        return _decode_token(credentials.credentials)
    except JwtAuthenticationError as exc:
        raise HTTPException(
            status_code=401,
            detail=str(exc),
            headers={
                "WWW-Authenticate": "Bearer",
            },
        ) from exc


def require_scope(
    required_scope: str,
):
    """
    Cria uma dependência que exige determinado scope no JWT.

    Exemplo:

        Depends(require_scope("composition:calculate"))
    """

    if not required_scope:
        raise ValueError(
            "O scope obrigatório não pode ser vazio."
        )

    def dependency(
        payload: dict = Depends(require_jwt),
    ) -> dict:
        scopes = payload.get("scope", [])

        if required_scope not in scopes:
            raise HTTPException(
                status_code=403,
                detail="Insufficient scope",
            )

        return payload

    return dependency


def clear_jwks_cache() -> None:
    """
    Limpa o cache local do JWKS.

    Útil principalmente para testes e rotação de chaves.
    """

    jwks_cache.clear()
