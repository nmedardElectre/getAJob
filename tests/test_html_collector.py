import httpx
from src.collectors.base import HtmlPageSourceConfig
from src.collectors.html_collector import SimpleHtmlJobCollector


def test_html_collector_parses_cards_and_fallback_description(mock_http_transport):
    html = """
    <html>
      <body>
        <div class="job-card">
          <h2 class="job-title"><a href="/careers/pm-1">Product Manager</a></h2>
          <span class="job-company">Nordic Lab</span>
          <span class="job-loc">Remote</span>
          <p class="job-desc">Gestion de roadmap   et coordination.</p>
        </div>
        <div class="job-card">
          <h2 class="job-title"><a href="https://careers.other.io/ops-2">Ops Lead</a></h2>
          <span class="job-loc">Lyon</span>
        </div>
        <div class="job-card">
          <span class="job-title">Sans lien cliquable</span>
        </div>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=html)

    mock_http_transport(handler)
    source = HtmlPageSourceConfig(
        name="html_board",
        url="https://example.org/careers",
        item_selector="div.job-card",
        title_selector=".job-title",
        company_selector=".job-company",
        location_selector=".job-loc",
        description_selector=".job-desc",
    )

    offers = SimpleHtmlJobCollector((source,)).collect()

    assert len(offers) == 2
    assert offers[0].title == "Product Manager"
    assert offers[0].url == "https://example.org/careers/pm-1"
    assert offers[0].company == "Nordic Lab"
    assert offers[0].location == "Remote"
    assert offers[0].raw_text == "Gestion de roadmap et coordination."

    assert offers[1].title == "Ops Lead"
    assert offers[1].url == "https://careers.other.io/ops-2"
    assert offers[1].company is None
    assert "Ops Lead" in offers[1].raw_text


def test_html_collector_handles_http_errors_and_empty_selectors(mock_http_transport, caplog):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "404" in url:
            return httpx.Response(404, text="Not Found", request=request)
        if "timeout" in url:
            raise httpx.ConnectTimeout("timeout", request=request)
        return httpx.Response(200, text="<html><body><p>Aucune carte ici</p></body></html>")

    mock_http_transport(handler)
    sources = (
        HtmlPageSourceConfig(
            name="h_404",
            url="https://example.org/404",
            item_selector=".card",
            title_selector="a",
        ),
        HtmlPageSourceConfig(
            name="h_timeout",
            url="https://example.org/timeout",
            item_selector=".card",
            title_selector="a",
        ),
        HtmlPageSourceConfig(
            name="h_empty",
            url="https://example.org/empty",
            item_selector=".card",
            title_selector="a",
        ),
    )

    with caplog.at_level("INFO"):
        offers = SimpleHtmlJobCollector(sources).collect()

    assert offers == []
    assert any("h_404" in rec.message and rec.levelname == "WARNING" for rec in caplog.records)
    assert any("h_timeout" in rec.message and rec.levelname == "WARNING" for rec in caplog.records)
    assert any("h_empty" in rec.message and "Aucun élément trouvé" in rec.message for rec in caplog.records)