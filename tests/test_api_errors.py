import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pc_daemon.api.errors import register_error_handlers
from pc_daemon.errors import ConflictError, NotFoundError, RuleError, ServiceError


@pytest.mark.parametrize(
    ("kind", "status"), [(NotFoundError, 404), (ConflictError, 409), (RuleError, 400)]
)
def test_new_service_error_is_translated_by_its_kind(kind: type[ServiceError], status: int) -> None:
    class ErrorOfFutureService(kind):  # type: ignore[misc, valid-type]
        pass

    app = FastAPI()
    register_error_handlers(app)

    @app.get("/")
    def refuse() -> None:
        raise ErrorOfFutureService("Not this time")

    response = TestClient(app).get("/")
    assert (response.status_code, response.json()) == (status, {"detail": "Not this time"})
