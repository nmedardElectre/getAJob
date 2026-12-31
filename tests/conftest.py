from collections.abc import Callable
import httpx
import pytest
from src.collectors import base as collector_base

TransportHandler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture
def mock_http_transport(monkeypatch: pytest.MonkeyPatch):
    def _install(handler: TransportHandler) -> None:
        transport = httpx.MockTransport(handler)

        def _fake_build_client(
            timeout: float = 15.0,
            extra_headers: dict[str, str] | None = None,
        ) -> httpx.Client:
            headers = {
                "User-Agent": "JobTrackerBot/1.0 (+local personal use)",
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
            }
            if extra_headers:
                headers.update(extra_headers)
            return httpx.Client(
                transport=transport,
                timeout=timeout,
                follow_redirects=True,
                headers=headers,
            )

        monkeypatch.setattr(collector_base, "build_http_client", _fake_build_client)
        monkeypatch.setattr("src.collectors.json_api_collector.build_http_client", _fake_build_client)
        monkeypatch.setattr("src.collectors.html_collector.build_http_client", _fake_build_client)

    return _install