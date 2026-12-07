"""Domain exception hierarchy mapped cleanly to RFC-7807 / structured JSON HTTP responses."""
from typing import Any
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class VitaeError(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "BAD_REQUEST"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None):
        self.message = message
        self.details = details or {}
        super().__init__(message)


class AuthenticationError(VitaeError):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "AUTHENTICATION_FAILED"


class PermissionDeniedError(VitaeError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "PERMISSION_DENIED"


class ResourceNotFoundError(VitaeError):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "RESOURCE_NOT_FOUND"


class ConflictError(VitaeError):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"


class SlotUnavailableError(ConflictError):
    error_code = "SLOT_UNAVAILABLE"


class IdempotencyConflictError(VitaeError):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    error_code = "IDEMPOTENCY_PAYLOAD_MISMATCH"


class IdempotencyInProgressError(ConflictError):
    error_code = "IDEMPOTENCY_REQUEST_IN_PROGRESS"


class RateLimitExceededError(VitaeError):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_code = "RATE_LIMIT_EXCEEDED"


class ConsentRequiredError(VitaeError):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "PATIENT_CONSENT_REQUIRED"


class ExternalServiceUnavailableError(VitaeError):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "EXTERNAL_SERVICE_UNAVAILABLE"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(VitaeError)
    async def handle_vitae_error(request: Request, exc: VitaeError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.error_code,
                    "message": exc.message,
                    "details": exc.details,
                    "request_id": request_id,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "في بيانات ناقصة أو غير صحيحة، ممكن تراجعها معانا خطوة بخطوة؟", "details": {"errors": exc.errors()}, "request_id": request_id}},
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        if exc.status_code == 404:
            message = "الدكتور ده مش موجود دلوقتي، تحب أرشحلك دكتور تاني في نفس التخصص؟"
        elif exc.status_code == 429:
            message = "طلبت كتير مرة واحدة، ولا يهمك استنى دقيقة صغيرة وأنا معاك"
        elif exc.status_code >= 500:
            message = "حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك"
        else:
            message = "ولا يهمك، فيه بيانات محتاجة مراجعة بسيطة، خليني أساعدك خطوة خطوة"
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": "HTTP_ERROR", "message": message, "details": {}, "request_id": request_id}})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "حصلت مشكلة صغيرة عندنا، ولا يهمك، جرب تاني بعد دقيقة وأنا معاك", "details": {}, "request_id": request_id}})