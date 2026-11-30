from fastapi.testclient import TestClient

from nutrifast_api import __version__
from nutrifast_api.main import app


def test_health_returns_ok() -> None:
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
