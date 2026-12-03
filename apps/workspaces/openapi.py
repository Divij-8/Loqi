from drf_spectacular.extensions import OpenApiAuthenticationExtension


class WorkspaceBearerScheme(OpenApiAuthenticationExtension):
    target_class = "apps.workspaces.authentication.ApiKeyAuthentication"
    name = "WorkspaceBearer"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer"}


class ProvisioningBearerScheme(OpenApiAuthenticationExtension):
    target_class = "apps.workspaces.authentication.ProvisioningTokenAuthentication"
    name = "ProvisioningBearer"

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer"}
