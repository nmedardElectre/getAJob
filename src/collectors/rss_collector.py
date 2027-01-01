from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import re
import feedparser
from src.collectors.base import JobCollector, RssFeedConfig
from src.models import JobOfferInput


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"\s+([.,;:!?])", r"\1", text)


def _normalize_published_at(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        dt = parsedate_to_datetime(cleaned)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        except ValueError:
            return cleaned
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


# Formats des flux LinkedIn :
# - rss.app : "<poste> bei <Entreprise> — <lieu>" (lieu facultatif avec "bei"), ou "at" / "chez" avec lieu.
# - RSSHub : "<Entreprise> is hiring <poste>"
_TITLE_META_RE = re.compile(
    r"^(?P<job>.+?) (?:(?:bei|at|chez) (?P<with_place>.+?) [—–] (?P<location>.+)|bei (?P<bei_only>.+))$"
)
_HIRING_TITLE_RE = re.compile(r"^(?P<company>.+?) is hiring (?P<job>.+)$")


def parse_rss_title(title: str) -> tuple[str, str | None, str | None]:
    clean = unescape(title).strip()
    hiring_match = _HIRING_TITLE_RE.match(clean)
    if hiring_match:
        return hiring_match.group("job").strip(), hiring_match.group("company").strip(), None
    match = _TITLE_META_RE.match(clean)
    if not match:
        return clean, None, None
    company = (match.group("with_place") or match.group("bei_only")).strip()
    location = match.group("location").strip() if match.group("location") else None
    return match.group("job").strip(), company, location


class RssJobCollector(JobCollector):
    def __init__(self, feed_urls: tuple[str | RssFeedConfig, ...]) -> None:
        self.feed_urls = feed_urls

    def collect(self) -> list[JobOfferInput]:
        offers: list[JobOfferInput] = []
        for feed in self.feed_urls:
            if isinstance(feed, RssFeedConfig):
                feed_url = feed.url
                configured_name = feed.name
                default_location = feed.default_location
            else:
                feed_url = feed
                configured_name = None
                default_location = None

            parsed = feedparser.parse(feed_url)
            source_name = configured_name or parsed.feed.get("title") or feed_url
            for entry in parsed.entries:
                link = entry.get("link")
                raw_title = entry.get("title")
                if not link or not raw_title:
                    continue
                clean_title, company_in_title, location_in_title = parse_rss_title(raw_title)
                summary = entry.get("summary") or entry.get("description") or ""
                published_raw = entry.get("published") or entry.get("updated")
                offers.append(
                    JobOfferInput(
                        source=source_name,
                        url=link,
                        title=clean_title,
                        company=company_in_title or entry.get("author"),
                        location=location_in_title or default_location,
                        published_at=_normalize_published_at(published_raw),
                        raw_text=_strip_html(summary),
                    )
                )
        return offers