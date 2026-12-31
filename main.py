import logging
from config.settings import settings
from src.collectors.base import JobCollector
from src.collectors.html_collector import SimpleHtmlJobCollector
from src.collectors.json_api_collector import JsonApiJobCollector
from src.collectors.rss_collector import RssJobCollector
from src.llm.client import StructuredLlmClient
from src.llm.scorer import JobScorer
from src.models import JobOfferInput
from src.tracker.db import JobRepository

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("job_tracker")


def _read_optional_file(path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""

def _collect_all_offers() -> list[JobOfferInput]:
    collectors: list[JobCollector] = [
        RssJobCollector(settings.rss_feeds),
        JsonApiJobCollector(settings.json_sources),
        SimpleHtmlJobCollector(settings.html_sources),
    ]
    all_offers: list[JobOfferInput] = []
    for collector in collectors:
        all_offers.extend(collector.collect())
    return all_offers


def run_daily_lot1() -> None:
    repo = JobRepository(settings.db_path)
    repo.init_schema()

    try:
        offers = _collect_all_offers()
        inserted_count = sum(1 for offer in offers if repo.insert_if_new(offer))
        logger.info("Offres collectées : %d | Nouvelles insérées : %d", len(offers), inserted_count)

        pending = repo.get_pending_offers()
        if not pending:
            logger.info("Aucune nouvelle offre à scorer.")
            return

        client = StructuredLlmClient(api_key=settings.llm_api_key, model=settings.llm_model)
        scorer = JobScorer(
            client=client,
            cv_text=_read_optional_file(settings.cv_path),
            context_text=_read_optional_file(settings.context_path),
            threshold=settings.score_threshold,
        )

        for row in pending:
            try:
                scoring = scorer.score_offer(
                    title=row["title"],
                    company=row["company"],
                    location=row["location"],
                    raw_text=row["raw_text"],
                )
                repo.update_scoring(row["id"], scoring)
                logger.info(
                    "Offre #%d (%s) -> %d/100 [%s]",
                    row["id"],
                    row["title"],
                    scoring.match_score,
                    scoring.decision,
                )
            except Exception as exc:
                # L'offre reste en statut 'new' pour être retentée au prochain run
                logger.error("Échec scoring offre #%d (%s) : %s", row["id"], row["title"], exc)

        shortlisted = repo.get_shortlisted_offers(settings.score_threshold)
        logger.info("Offres retenues (>= %d) : %d", settings.score_threshold, len(shortlisted))
        for item in shortlisted:
            logger.info(
                "  - [%d/100] %s (%s) — %s",
                item["match_score"],
                item["title"],
                item["company"] or "?",
                item["url"],
            )
    finally:
        repo.close()


if __name__ == "__main__":
    run_daily_lot1()