from rest_framework.exceptions import ValidationError
from rest_framework.views import exception_handler


class ContractValidationError(ValidationError):
    def __init__(self, detail):
        self.contract_detail = detail
        super().__init__(detail)


def api_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ContractValidationError):
        response.status_code = 422
        response.data = {"detail": exc.contract_detail}
        return response

    if isinstance(exc, ValidationError):
        response.status_code = 422

    if isinstance(response.data, dict) and set(response.data) == {"detail"}:
        detail = response.data["detail"]
    else:
        detail = response.data
    response.data = {"detail": detail}
    return response
