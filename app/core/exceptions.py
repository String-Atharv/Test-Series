from typing import Any,Dict
from fastapi import FastAPI,Request
from starlette.responses import JSONResponse
import logging

# this is the common Exception class which contains the common attributes like message,detais and other child excecption class inherits this class so we don't need to define common attributes in every child class and also if any child class is not definig any attribute it will use the parent class attribute
logger=logging.getLogger("test_series")
class AppError(Exception):
    status_code=500
    error_code="internal_server_error"

    def __init__(self,
    message:str,
    *,
    status_code:int|None=None,
    error_code:str|None=None,
    details:dict[str,Any] |None=None,
    )->None:
        super().__init__(message)
        self.message=message # here self.message creates instnace attributes so we don't need to define local variables inside class
        self.status_code=status_code or self.status_code
        self.error_code=error_code or self.error_code
        self.details=details


class ResourcenNotFoundError(AppError):
    """
    Raised when the requested resource does not exits
    """
    status_code=404
    error_code="resource_not_found"


class PermissionDeniedError(AppError):
    """Raised when the authenticated user lacks permission for an action."""

    status_code = 403
    error_code = "permission_denied"


class ConflictError(AppError):
    """Raised on uniqueness or state conflicts."""

    status_code = 409
    error_code = "conflict"


class InvalidStateTransitionError(AppError):
    """Raised when a lifecycle state transition is not permitted."""

    status_code = 409
    error_code = "invalid_state_transition"


class DomainValidationError(AppError):
    """Raised when domain-level business validation fails."""

    status_code = 422
    error_code = "validation_error"

class AuthenticationError(AppError):
    """
    Raised on authentication failures
    """
    status_code=401
    error_code="authentication_error"
    headers={"WWW-Authenticate":"Bearer"}

# we defined the custom business exceptions above , now we need to handle these exceptions when they occur

def register_exception_handlers(app: FastAPI) -> None:
    # when any AppError exceptions occurs then handle it by below function
    @app.exception_handler(AppError)
    async def app_error_handler(request:Request,exception:AppError)->JSONResponse:
        # get the request_id for tracebility , debugging
        request_id=getattr(request.state,"request_id",None)
        # log the exception as application log
        logger.warning(
            "Domain Error : %s (%s) on %s %s [request_id=%s]",
            exception.error_code,
            exception.message,
            request.method,
            request.url.path,
            request_id
        )
        payload:Dict[str,Any]={
            "error":{"code":exception.error_code,"message":exception.message,"request_id":request_id}
        }
        if exception.details is not None:
            payload["error"]["details"]=exception.details
        return JSONResponse(status_code=exception.status_code,content=payload)

    # if any exception other than AppError occurs then handle it by below function
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception(
            "Unhandled error on %s %s [request_id=%s]",
            request.method,
            request.url.path,
            request_id,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                        "code": "internal_server_error",
                        "message": "An unexpected error occurred.",
                        "request_id": request_id,
                    }
                },
            )
