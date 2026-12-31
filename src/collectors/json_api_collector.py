import logging
from typing import Any
import httpx
from src.collectors.base import (
    JobCollector,
    JsonApiSourceConfig,
    build_http_client,
    extract_by_path,
    resolve_url,
)
from src.models import JobOfferInput

logger = logging.getLogger("job_tracker.json_collector")


class JsonApiJobCollector(JobCollector):
    def __init__(self, sources: tuple[JsonApiSourceConfig, ...], timeout: float = 15.0) -> None:
        self.sources = sources
        self.timeout = timeout

    def collect(self) -> list[JobOfferInput]:
        offers: list[JobOfferInput] = []
        for source in self.sources:
            try:
                offers.extend(self._fetch_source(source))
            except httpx.TimeoutException:
                logger.warning("Timeout API JSON sur '%s' (%s)", source.name, source.url)
            except httpx.HTTPStatusError as exc:
                logger.warning(
                    "Erreur HTTP %s sur API JSON '%s' (%s)",
                    exc.response.status_code,
                    source.name,
                    source.url,
                )
            except httpx.RequestError as exc:
                logger.warning("Erreur réseau sur API JSON '%s' : %s", source.name, exc)
            except ValueError as exc:
                logger.warning("JSON invalide ou structure inattendue sur '%s' : %s", source.name, exc)
        return offers

    def _fetch_source(self, source: JsonApiSourceConfig) -> list[JobOfferInput]:
        with build_http_client(timeout=self.timeout, extra_headers=source.headers) as client:
            response = client.get(source.url)
            response.raise_for_status()
            payload = response.json()

        raw_items = extract_by_path(payload, source.items_path)
        if not isinstance(raw_items, list):
            raise ValueError(f"Chemin {source.items_path} absent ou non-liste")

        parsed: list[JobOfferInput] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            offer = self._normalize_item(item, source)
            if offer is not None:
                parsed.append(offer)
        return parsed

    def _normalize_item(self, item: dict[str, Any], source: JsonApiSourceConfig) -> JobOfferInput | None:
        title = str(item.get(source.title_key) or "").strip()
        raw_link = item.get(source.url_key)
        url = resolve_url(str(raw_link) if raw_link is not None else None, source.base_url or source.url)
        if not title or not url:
            return None

        company = str(item.get(source.company_key)).strip() if source.company_key and item.get(source.company_key) else None
        location = (
            str(item.get(source.location_key)).strip()
            if source.location_key and item.get(source.location_key)
            else None
        )
        published_at = (
            str(item.get(source.published_key)).strip()
            if source.published_key and item.get(source.published_key)
            else None
        )
        description = str(item.get(source.description_key) or "").strip()

        return JobOfferInput(
            source=source.name,
            url=url,
            title=title,
            company=company,
            location=location,
            published_at=published_at,
            raw_text=description,
        )