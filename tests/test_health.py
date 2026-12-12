import uuid

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_read_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "knowledgeops-api"}

    request_id = response.headers["x-request-id"]

    assert str(uuid.UUID(request_id)) == request_id


def test_health_preserves_supplied_request_id():
    request_id = "upstream-request-123"

    response = client.get(
        "/health",
        headers={
            "X-Request-ID": request_id,
        },
    )

    assert response.status_code == 200
    assert response.headers["x-request-id"] == request_id
