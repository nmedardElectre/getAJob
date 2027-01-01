from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin
import httpx
from src.models import JobOfferInput


@dataclass(frozen=True)
class RssFeedConfig:
    url: str
    name: str | None = None
    default_location: str | None = None


@dataclass(frozen=True)
class JsonApiSourceConfig:
    name: str
    url: str
    items_path: tuple[str, ...] = ("jobs",)          # Chemin vers la liste d'offres dans le JSON
    title_key: str = "title"
    url_key: str = "url"
    company_key: str | None = "company"
    location_key: str | None = "location"
    published_key: str | None = "published_at"
    description_key: str = "description"
    base_url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class HtmlPageSourceConfig:
    name: str
    url: str
    item_selector: str                               # Sélecteur CSS de chaque carte/ligne d'offre
    title_selector: str                              # Sélecteur CSS du titre / lien (<a> ou contenant)
    company_selector: str | None = None
    location_selector: str | None = None
    published_selector: str | None = None
    description_selector: str | None = None
    # Si renseigné : chaque offre est ouverte (son URL) et la description complète
    # est extraite de la page de détail avec ce sélecteur.
    detail_description_selector: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


class JobCollector(ABC):
    @abstractmethod
    def collect(self) -> list[JobOfferInput]:
        """Récupère et normalise les offres. Ne doit pas faire planter tout le lot en cas d'erreur source."""


def build_http_client(timeout: float = 15.0, extra_headers: dict[str, str] | None = None) -> httpx.Client:
    headers = {
        "User-Agent": "JobTrackerBot/1.0 (+local personal use)",
        "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
    }
    if extra_headers:
        headers.update(extra_headers)
    return httpx.Client(timeout=timeout, follow_redirects=True, headers=headers)


def extract_by_path(payload: Any, path: tuple[str, ...]) -> Any:
    current = payload
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return None
        current = current[key]
    return current


def resolve_url(raw_url: str | None, base_url: str | None) -> str | None:
    if not raw_url:
        return None
    cleaned = raw_url.strip()
    if not cleaned:
        return None
    return urljoin(base_url, cleaned) if base_url else cleaned