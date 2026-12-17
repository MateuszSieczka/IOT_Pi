from collections.abc import Callable, Mapping
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from pc_daemon.errors import ConflictError, NotFoundError, RuleError, ServiceError

_STATUS_BY_KIND: Final[Mapping[type[ServiceError], int]] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    RuleError: status.HTTP_400_BAD_REQUEST,
}


def _respond_with(status_code: int) -> Callable[[Request, Exception], JSONResponse]:
    def handle(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handle


def register_error_handlers(app: FastAPI) -> None:
    """Translate refusals reported by services, including their subclasses, into responses."""
    for kind, status_code in _STATUS_BY_KIND.items():
        app.add_exception_handler(kind, _respond_with(status_code))
