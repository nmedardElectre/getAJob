from html import unescape
import re
import feedparser
from src.collectors.base import JobCollector
from src.models import JobOfferInput


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


# Format des flux LinkedIn : "<poste> bei <Entreprise> — <lieu>" (lieu facultatif avec "bei"),
# ou "at" / "chez" quand le lieu est présent.
_TITLE_META_RE = re.compile(
    r"^(?P<job>.+?) (?:(?:bei|at|chez) (?P<with_place>.+?) [—–] (?P<location>.+)|bei (?P<bei_only>.+))$"
)


def parse_rss_title(title: str) -> tuple[str, str | None, str | None]:
    match = _TITLE_META_RE.match(title)
    if not match:
        return title, None, None
    company = (match.group("with_place") or match.group("bei_only")).strip()
    location = match.group("location").strip() if match.group("location") else None
    return match.group("job").strip(), company, location


class RssJobCollector(JobCollector):
    def __init__(self, feed_urls: tuple[str, ...]) -> None:
        self.feed_urls = feed_urls

    def collect(self) -> list[JobOfferInput]:
        offers: list[JobOfferInput] = []
        for feed_url in self.feed_urls:
            parsed = feedparser.parse(feed_url)
            source_name = parsed.feed.get("title") or feed_url
            for entry in parsed.entries:
                link = entry.get("link")
                title = entry.get("title")
                if not link or not title:
                    continue
                _, company_in_title, location_in_title = parse_rss_title(title)
                summary = entry.get("summary") or entry.get("description") or ""
                offers.append(
                    JobOfferInput(
                        source=source_name,
                        url=link,
                        title=title,
                        company=company_in_title or entry.get("author"),
                        location=location_in_title,
                        published_at=entry.get("published") or entry.get("updated"),
                        raw_text=_strip_html(summary),
                    )
                )
        return offers