from dataclasses import dataclass
from pathlib import Path
import os
from dotenv import load_dotenv
from src.collectors.base import HtmlPageSourceConfig, JsonApiSourceConfig, RssFeedConfig

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    db_path: Path = BASE_DIR / "data" / "applications.db"
    cv_path: Path = BASE_DIR / "data" / "profile" / "cv.md"
    context_path: Path = BASE_DIR / "data" / "profile" / "context.md"
    samples_dir: Path = BASE_DIR / "data" / "profile" / "letters"
    letters_dir: Path = BASE_DIR / "data" / "letters"
    rss_feeds: tuple[RssFeedConfig, ...] = (
        # "https://rss.app/feeds/yhDY0egvCwzoMeSR.xml",
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Genève",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2FIng%C3%A9nieur%2520DevOps%252C%2FgeoId%3D90009886%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Genève",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2FScience%2520des%2520donn%C3%A9es%252C%2FgeoId%3D90009886%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Genève",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2Fdata%2520scientist%252C%2FgeoId%3D90009886%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Lausanne",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2FIng%C3%A9nieur%2520DevOps%252C%2FgeoId%3D90009889%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Lausanne",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2FScience%2520des%2520donn%C3%A9es%252C%2FgeoId%3D90009889%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
        RssFeedConfig(
            name="linkedin_rss",
            default_location="Lausanne",
            url="http://localhost:8081/makefulltextfeed.php?url=rsshub%3A1200%2Flinkedin%2Fjobs%2Fall%2F2-4%2Fdata%2520scientist%252C%2FgeoId%3D90009889%26f_TPR%3Dr604800&max=200&links=preserve&exc=&submit=Create+Feed",
        ),
    )
    json_sources: tuple[JsonApiSourceConfig, ...] = (
        
    )
    html_sources: tuple[HtmlPageSourceConfig, ...] = (
        HtmlPageSourceConfig(
            name="jobup",
            url="https://www.jobup.ch/fr/emplois/?location=gen%C3%A8ve&publication-date=7&term=data%20scientist",
            item_selector='[data-cy="serp-item"]',
            title_selector='a[data-cy="job-link"]',
            # Classes CSS générées : on se base sur la structure et le libellé visible
            company_selector="div > div + p",
            location_selector='div:has(> span:-soup-contains("Lieu de travail")) > p',
            detail_description_selector='[data-cy="vacancy-description"]',
            headers={"User-Agent": "Mozilla/5.0"},
        ),
        HtmlPageSourceConfig(
            name="jobup",
            url="https://www.jobup.ch/fr/emplois/?location=lausanne&publication-date=7&term=data%20scientist",
            item_selector='[data-cy="serp-item"]',
            title_selector='a[data-cy="job-link"]',
            # Classes CSS générées : on se base sur la structure et le libellé visible
            company_selector="div > div + p",
            location_selector='div:has(> span:-soup-contains("Lieu de travail")) > p',
            detail_description_selector='[data-cy="vacancy-description"]',
            headers={"User-Agent": "Mozilla/5.0"},
        ),
    )

    score_threshold: int = 70
    llm_model: str = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")


settings = Settings()