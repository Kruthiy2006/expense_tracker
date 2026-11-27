import pytest
from httpx import ASGITransport, AsyncClient

from app.config.settings import settings
from app.main import app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def test_health_returns_ok(client):
    response = await client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_health_allows_configured_origins(client):
    for origin in settings.cors_origins:
        response = await client.get("/api/health", headers={"Origin": origin})

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


async def test_health_omits_cors_headers_for_unconfigured_origin(client):
    response = await client.get("/api/health", headers={"Origin": "https://unconfigured.example"})

    assert "access-control-allow-origin" not in response.headers
