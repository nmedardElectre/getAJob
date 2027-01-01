from dataclasses import replace
from datetime import datetime, timezone
import json
import logging
import re
import time
from bs4 import BeautifulSoup, Tag
import httpx
from src.collectors.base import (
    HtmlPageSourceConfig,
    JobCollector,
    build_http_client,
    resolve_url,
)
from src.models import JobOfferInput

logger = logging.getLogger("job_tracker.html_collector")


def _clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def _normalize_iso_date(raw: str | None) -> str | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        dt = datetime.fromisoformat(cleaned.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except ValueError:
        return cleaned


def _extract_json_ld_job_posting(soup: BeautifulSoup) -> dict:
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            payload = json.loads(script.string or "")
        except (TypeError, ValueError):
            continue
        candidates = payload if isinstance(payload, list) else [payload]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


class SimpleHtmlJobCollector(JobCollector):
    def __init__(self, sources: tuple[HtmlPageSourceConfig, ...], timeout: float = 15.0, detail_delay: float = 0.5) -> None:
        self.sources = sources
        self.timeout = timeout
        self.detail_delay = detail_delay  # pause entre deux pages de détail

    def collect(self) -> list[JobOfferInput]:
        offers: list[JobOfferInput] = []
        for source in self.sources:
            try:
                offers.extend(self._fetch_source(source))
            except httpx.TimeoutException:
                logger.warning("Timeout HTML sur '%s' (%s)", source.name, source.url)
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "Erreur HTTP %s sur page HTML '%s' (%s)",
                    exc.response.status_code,
                    source.name,
                    source.url,
                )
            except httpx.RequestError as exc:
                logger.warning("Erreur réseau sur page HTML '%s' : %s", source.name, exc)
            except Exception as exc:
                logger.warning("Erreur de parsing HTML sur '%s' : %s", source.name, exc)
        return offers

    def _fetch_source(self, source: HtmlPageSourceConfig) -> list[JobOfferInput]:
        with build_http_client(timeout=self.timeout, extra_headers=source.headers) as client:
            response = client.get(source.url)
            response.raise_for_status()
            html = response.text

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(source.item_selector)
        if not cards:
            logger.info("Aucun élément trouvé pour le sélecteur '%s' sur '%s'", source.item_selector, source.name)
            return []

        offers: list[JobOfferInput] = []
        for card in cards:
            offer = self._parse_card(card, source)
            if offer is not None:
                offers.append(offer)

        if source.detail_description_selector:
            offers = self._enrich_with_details(offers, source)
        return offers

    def _enrich_with_details(
        self, offers: list[JobOfferInput], source: HtmlPageSourceConfig
    ) -> list[JobOfferInput]:
        """Ouvre la page de détail de chaque offre pour récupérer la description complète."""
        enriched: list[JobOfferInput] = []
        with build_http_client(timeout=self.timeout, extra_headers=source.headers) as client:
            for offer in offers:
                try:
                    response = client.get(offer.url)
                    response.raise_for_status()
                    detail_soup = BeautifulSoup(response.text, "html.parser")
                    updates: dict[str, str | None] = {}
                    node = detail_soup.select_one(source.detail_description_selector)
                    detail = _clean_text(node.get_text(" ", strip=True)) if node else ""
                    if detail:
                        updates["raw_text"] = detail
                    job_posting = _extract_json_ld_job_posting(detail_soup)
                    if not offer.published_at and job_posting.get("datePosted"):
                        updates["published_at"] = _normalize_iso_date(str(job_posting["datePosted"]))
                    if not offer.company and isinstance(job_posting.get("hiringOrganization"), dict):
                        org_name = _clean_text(str(job_posting["hiringOrganization"].get("name") or ""))
                        if org_name:
                            updates["company"] = org_name
                    if updates:
                        offer = replace(offer, **updates)
                except httpx.HTTPError as exc:
                    logger.warning("Détail indisponible pour '%s' (%s) : %s", offer.title, offer.url, exc)
                enriched.append(offer)
                time.sleep(self.detail_delay)
        return enriched

    def _extract_text(self, card: Tag, selector: str | None) -> str | None:
        if not selector:
            return None
        node = card.select_one(selector)
        if not node:
            return None
        text = _clean_text(node.get_text(" ", strip=True))
        return text or None

    def _parse_card(self, card: Tag, source: HtmlPageSourceConfig) -> JobOfferInput | None:
        title_node = card.select_one(source.title_selector)
        if not title_node:
            return None

        # L'attribut title (s'il existe) est plus propre que le texte, qui peut englober toute la carte
        title = _clean_text(str(title_node.get("title") or "")) or _clean_text(title_node.get_text(" ", strip=True))
        link_tag = title_node if title_node.name == "a" and title_node.has_attr("href") else title_node.select_one("a[href]")
        raw_href = link_tag["href"] if link_tag and link_tag.has_attr("href") else None
        url = resolve_url(str(raw_href) if raw_href else None, source.url)

        if not title or not url:
            return None

        company = self._extract_text(card, source.company_selector)
        location = self._extract_text(card, source.location_selector)
        published_at = _normalize_iso_date(self._extract_text(card, source.published_selector))
        description = self._extract_text(card, source.description_selector) or _clean_text(card.get_text(" ", strip=True))

        return JobOfferInput(
            source=source.name,
            url=url,
            title=title,
            company=company,
            location=location,
            published_at=published_at,
            raw_text=description,
        )