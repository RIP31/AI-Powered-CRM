from httpx import AsyncClient


async def test_health_reports_database_and_redis(client: AsyncClient) -> None:
    response = await client.get("/health")
    body = response.json()
    assert body["checks"]["database"] == "ok"
    # Redis is optional for the test run; when it's up, the endpoint must say so.
    if body["checks"]["redis"] == "ok":
        assert response.status_code == 200
        assert body["status"] == "ok"
    else:
        assert response.status_code == 503


async def test_responses_carry_request_id(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"
