import feedparser
import pytest
from src.collectors.base import RssFeedConfig
from src.collectors.rss_collector import RssJobCollector


@pytest.fixture
def mock_rss_feeds(monkeypatch: pytest.MonkeyPatch):
    real_parse = feedparser.parse

    def _install(xml_by_url: dict[str, str]) -> None:
        def _fake_parse(url_or_content: str, *args, **kwargs):
            payload = xml_by_url.get(url_or_content, url_or_content)
            return real_parse(payload, *args, **kwargs)

        monkeypatch.setattr(feedparser, "parse", _fake_parse)

    return _install


def test_rss_collector_parses_rss2_and_strips_html(mock_rss_feeds):
    rss_url = "https://example.org/rss.xml"
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Offres Tech Suisse</title>
        <link>https://example.org</link>
        <description>Flux de test</description>
        <item>
          <title>Chef de projet Python</title>
          <link>https://example.org/jobs/1</link>
          <author>TechCorp</author>
          <pubDate>Sun, 06 Dec 2026 08:00:00 GMT</pubDate>
          <description><![CDATA[
            <p>Pilotage &amp; <strong>automatisation</strong>.<br/>
            Télétravail   partiel.</p>
          ]]></description>
        </item>
      </channel>
    </rss>
    """
    mock_rss_feeds({rss_url: rss_xml})

    offers = RssJobCollector((rss_url,)).collect()

    assert len(offers) == 1
    assert offers[0].source == "Offres Tech Suisse"
    assert offers[0].title == "Chef de projet Python"
    assert offers[0].url == "https://example.org/jobs/1"
    assert offers[0].company == "TechCorp"
    assert offers[0].published_at == "2026-12-06T08:00:00+00:00"
    assert offers[0].raw_text == "Pilotage & automatisation. Télétravail partiel."


def test_rss_collector_parses_atom_feed(mock_rss_feeds):
    atom_url = "https://example.org/atom.xml"
    atom_xml = """<?xml version="1.0" encoding="utf-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>Flux Atom Produit</title>
      <entry>
        <title>Product Owner</title>
        <link href="https://example.org/atom/jobs/42" />
        <author><name>Studio Alpine</name></author>
        <updated>2026-12-05T10:30:00Z</updated>
        <summary>&lt;div&gt;Cadrage &lt;em&gt;produit&lt;/em&gt; &amp;amp; suivi.&lt;/div&gt;</summary>
      </entry>
    </feed>
    """
    mock_rss_feeds({atom_url: atom_xml})

    offers = RssJobCollector((atom_url,)).collect()

    assert len(offers) == 1
    assert offers[0].source == "Flux Atom Produit"
    assert offers[0].title == "Product Owner"
    assert offers[0].url == "https://example.org/atom/jobs/42"
    assert offers[0].company == "Studio Alpine"
    assert offers[0].published_at == "2026-12-05T10:30:00+00:00"
    assert offers[0].raw_text == "Cadrage produit & suivi."


def test_rss_collector_skips_incomplete_entries(mock_rss_feeds):
    rss_url = "https://example.org/partial.xml"
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <item>
          <link>https://example.org/jobs/no-title</link>
          <description>Titre manquant</description>
        </item>
        <item>
          <title>Offre sans lien</title>
          <description>Lien manquant</description>
        </item>
        <item>
          <title>Offre valide minimale</title>
          <link>https://example.org/jobs/valid</link>
        </item>
      </channel>
    </rss>
    """
    mock_rss_feeds({rss_url: rss_xml})

    offers = RssJobCollector((rss_url,)).collect()

    assert len(offers) == 1
    assert offers[0].source == rss_url
    assert offers[0].title == "Offre valide minimale"
    assert offers[0].url == "https://example.org/jobs/valid"
    assert offers[0].raw_text == ""


def test_rss_collector_parses_rsshub_hiring_title_and_feed_config(mock_rss_feeds):
    rss_url = "http://localhost:8081/feed.xml"
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>LinkedIn Job Listing | Keywords: data scientist</title>
        <item>
          <title>Pictet Group is hiring Master&amp;#039;s Thesis - AI &amp;amp; Automation</title>
          <link>https://ch.linkedin.com/jobs/view/1234</link>
          <pubDate>Wed, 16 Dec 2026 00:00:00 +0000</pubDate>
          <description>Description complète.</description>
        </item>
      </channel>
    </rss>
    """
    mock_rss_feeds({rss_url: rss_xml})
    feed = RssFeedConfig(url=rss_url, name="linkedin_rss", default_location="Genève")

    offers = RssJobCollector((feed,)).collect()

    assert len(offers) == 1
    assert offers[0].source == "linkedin_rss"
    assert offers[0].title == "Master's Thesis - AI & Automation"
    assert offers[0].company == "Pictet Group"
    assert offers[0].location == "Genève"
    assert offers[0].published_at == "2026-12-16T00:00:00+00:00"