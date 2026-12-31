import httpx
from src.collectors.base import JsonApiSourceConfig
from src.collectors.json_api_collector import JsonApiJobCollector


def test_json_collector_normalizes_valid_offers(mock_http_transport):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "jobs": [
                        {
                            "title": "  Chef de projet IT  ",
                            "url": "/jobs/101",
                            "company": "Acme",
                            "location": "Genève",
                            "published_at": "2026-12-01",
                            "description": "Pilotage produit et delivery.",
                        },
                        {
                            "title": "Offre sans URL ignorée",
                            "url": "",
                            "description": "Incomplète",
                        },
                    ]
                }
            },
        )

    mock_http_transport(handler)
    source = JsonApiSourceConfig(
        name="acme_api",
        url="https://example.org/api/v1/jobs",
        items_path=("data", "jobs"),
        base_url="https://example.org",
    )

    offers = JsonApiJobCollector((source,)).collect()

    assert len(offers) == 1
    assert offers[0].source == "acme_api"
    assert offers[0].title == "Chef de projet IT"
    assert offers[0].url == "https://example.org/jobs/101"
    assert offers[0].company == "Acme"
    assert offers[0].location == "Genève"
    assert offers[0].raw_text == "Pilotage produit et delivery."


def test_json_collector_handles_errors_without_crashing_other_sources(mock_http_transport, caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "timeout" in url:
            raise httpx.ReadTimeout("timed out", request=request)
        if "network" in url:
            raise httpx.ConnectError("connection refused", request=request)
        if "http500" in url:
            return httpx.Response(500, json={"error": "server error"}, request=request)
        if "badjson" in url:
            return httpx.Response(200, content=b"{not-valid-json", request=request)
        if "badpath" in url:
            return httpx.Response(200, json={"unexpected": {}}, request=request)
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "title": "Développeur Python",
                        "url": "https://example.org/jobs/ok",
                        "description": "Backend et automatisation.",
                    }
                ]
            },
        )

    mock_http_transport(handler)
    sources = (
        JsonApiSourceConfig(name="s_timeout", url="https://example.org/timeout"),
        JsonApiSourceConfig(name="s_network", url="https://example.org/network"),
        JsonApiSourceConfig(name="s_500", url="https://example.org/http500"),
        JsonApiSourceConfig(name="s_badjson", url="https://example.org/badjson"),
        JsonApiSourceConfig(name="s_badpath", url="https://example.org/badpath"),
        JsonApiSourceConfig(name="s_ok", url="https://example.org/ok"),
    )

    with caplog.at_level("WARNING"):
        offers = JsonApiJobCollector(sources).collect()

    assert len(offers) == 1
    assert offers[0].title == "Développeur Python"
    assert any("s_timeout" in rec.message for rec in caplog.records)
    assert any("s_network" in rec.message for rec in caplog.records)
    assert any("s_500" in rec.message for rec in caplog.records)
    assert any("s_badjson" in rec.message for rec in caplog.records)
    assert any("s_badpath" in rec.message for rec in caplog.records)