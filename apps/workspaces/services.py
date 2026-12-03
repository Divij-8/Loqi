import hashlib
import secrets

from apps.workspaces.models import APIKey


def issue_api_key(workspace_id, name: str) -> tuple[APIKey, str]:
    key_id = secrets.token_hex(16)
    secret = secrets.token_urlsafe(32)
    api_key = APIKey(
        id=key_id,
        workspace_id=workspace_id,
        name=name,
        secret_hash=hashlib.sha256(secret.encode("utf-8")).digest(),
    )
    return api_key, f"lq_live_{key_id}_{secret}"
