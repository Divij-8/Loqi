import hashlib
import hmac
from dataclasses import dataclass
from uuid import UUID

from django.conf import settings
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import APIException, AuthenticationFailed

from apps.workspaces.models import APIKey, Workspace


@dataclass(frozen=True)
class WorkspacePrincipal:
    workspace_id: UUID
    name: str
    slug: str
    is_authenticated: bool = True


@dataclass(frozen=True)
class ProvisioningPrincipal:
    is_authenticated: bool = True


class ProvisioningUnavailable(APIException):
    status_code = 503
    default_detail = "Workspace provisioning is not configured"
    default_code = "provisioning_unavailable"


def parse_api_key(value: str) -> tuple[str, str] | None:
    parts = value.split("_", 3)
    if len(parts) != 4 or parts[:2] != ["lq", "live"]:
        return None

    key_id, secret = parts[2], parts[3]
    if len(key_id) != 32 or not secret:
        return None
    return key_id, secret


class BearerAuthentication(BaseAuthentication):
    error_detail = "A valid API key is required"

    def authenticate_header(self, request) -> str:
        return "Bearer"

    def _bearer_value(self, request) -> bytes:
        authorization = get_authorization_header(request)
        if not authorization.startswith(b"Bearer "):
            raise AuthenticationFailed(self.error_detail)
        return authorization[7:]


class ApiKeyAuthentication(BearerAuthentication):
    def authenticate(self, request):
        bearer = self._bearer_value(request)
        parsed = parse_api_key(bearer.decode("latin-1"))
        if parsed is None:
            raise AuthenticationFailed(self.error_detail)

        key_id, secret = parsed
        api_key = (
            APIKey.objects.select_related("workspace")
            .filter(pk=key_id, revoked_at__isnull=True)
            .first()
        )
        if api_key is None:
            raise AuthenticationFailed(self.error_detail)

        supplied_digest = hashlib.sha256(secret.encode("utf-8")).digest()
        if not hmac.compare_digest(api_key.secret_hash, supplied_digest):
            raise AuthenticationFailed(self.error_detail)

        try:
            workspace = api_key.workspace
        except Workspace.DoesNotExist as exc:
            raise AuthenticationFailed(self.error_detail) from exc

        principal = WorkspacePrincipal(
            workspace_id=workspace.pk,
            name=workspace.name,
            slug=workspace.slug,
        )
        return principal, api_key.pk


class ProvisioningTokenAuthentication(BearerAuthentication):
    error_detail = "Valid provisioning credentials are required"

    def authenticate(self, request):
        expected = settings.LOQI_PROVISIONING_TOKEN
        if expected is None:
            raise ProvisioningUnavailable()

        supplied = self._bearer_value(request)
        if not hmac.compare_digest(supplied, expected.encode("utf-8")):
            raise AuthenticationFailed(self.error_detail)

        return ProvisioningPrincipal(), "provisioning"
