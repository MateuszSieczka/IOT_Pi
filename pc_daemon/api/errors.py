from collections.abc import Callable, Mapping
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from pc_daemon.services import (
    ConfigConflictError,
    ConfigError,
    ConfigNotFoundError,
    ConfigRuleError,
)

_STATUS_BY_ERROR: Final[Mapping[type[ConfigError], int]] = {
    ConfigNotFoundError: status.HTTP_404_NOT_FOUND,
    ConfigConflictError: status.HTTP_409_CONFLICT,
    ConfigRuleError: status.HTTP_400_BAD_REQUEST,
}


def _respond_with(status_code: int) -> Callable[[Request, Exception], JSONResponse]:
    def handle(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handle


def register_error_handlers(app: FastAPI) -> None:
    """Translate configuration errors raised by services into HTTP responses."""
    for error, status_code in _STATUS_BY_ERROR.items():
        app.add_exception_handler(error, _respond_with(status_code))
