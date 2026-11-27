def test_health_ok(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["app"] == "Shikayat Saathi"
    assert body["ai_provider"] == "mock"
    assert body["simulated"] is True


def test_health_works_without_api_keys(client, monkeypatch):
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "AWS_ACCESS_KEY_ID"):
        monkeypatch.delenv(key, raising=False)
    assert client.get("/api/health").status_code == 200


def test_unknown_route_404(client):
    assert client.get("/api/does-not-exist").status_code == 404
