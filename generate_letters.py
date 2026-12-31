import logging
import re
import unicodedata
from pathlib import Path
from config.settings import BASE_DIR, settings
from src.collectors.rss_collector import parse_rss_title
from src.llm.client import StructuredLlmClient
from src.llm.letter_writer import LetterWriter
from src.tracker.db import JobRepository

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("job_tracker.letters")


def _read_optional_file(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _read_samples(directory: Path) -> list[str]:
    if not directory.is_dir():
        return []
    files = sorted(p for p in directory.iterdir() if p.suffix.lower() in (".md", ".txt"))
    return [p.read_text(encoding="utf-8").strip() for p in files]


def _slug(value: str | None, max_len: int = 40) -> str:
    text = unicodedata.normalize("NFKD", value or "inconnu").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:max_len] or "inconnu"


def _write_index(repo: JobRepository, letters_dir: Path) -> None:
    lines = ["# Lettres de motivation", "", "| Score | Poste | Entreprise | Lieu | Statut | Lettre | Annonce |", "|---|---|---|---|---|---|---|"]
    for row in repo.get_letters_for_index():
        clean_title, _, location_in_title = parse_rss_title(row["title"])
        location = row["location"] or location_in_title
        letter_rel = Path(row["draft_letter_path"]).relative_to(letters_dir.relative_to(BASE_DIR)).as_posix()
        lines.append(
            f"| {row['match_score']} | {clean_title} | {row['company'] or '?'} | {location or '?'} "
            f"| {row['status']} | [lettre]({letter_rel}) | [annonce]({row['url']}) |"
        )
    (letters_dir / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_generate_letters() -> None:
    repo = JobRepository(settings.db_path)
    repo.init_schema()
    try:
        offers = repo.get_offers_needing_letter(settings.score_threshold)
        if not offers:
            logger.info("Aucune lettre à générer.")
            return

        client = StructuredLlmClient(api_key=settings.llm_api_key, model=settings.llm_model)
        writer = LetterWriter(
            client=client,
            cv_text=_read_optional_file(settings.cv_path),
            context_text=_read_optional_file(settings.context_path),
            sample_letters=_read_samples(settings.samples_dir),
        )

        for row in offers:
            try:
                clean_title, _, location_in_title = parse_rss_title(row["title"])
                location = row["location"] or location_in_title
                research = writer.research_company(row["company"], clean_title, location)
                letter = writer.write_letter(
                    clean_title, row["company"], location, row["raw_text"], research, row["score_rationale"]
                )
                folder = settings.letters_dir / f"{row['id']:04d}_{_slug(row['company'])}_{_slug(clean_title)}"
                folder.mkdir(parents=True, exist_ok=True)
                header = (
                    f"# {clean_title} — {row['company'] or 'Entreprise inconnue'}\n\n"
                    f"- Lieu : {location or 'non précisé'}\n"
                    f"- Score : {row['match_score']}/100\n"
                    f"- Annonce : {row['url']}\n\n---\n\n"
                )
                letter_path = folder / "lettre.md"
                letter_path.write_text(header + letter + "\n", encoding="utf-8")
                (folder / "recherche.md").write_text(research + "\n", encoding="utf-8")
                repo.save_letter_path(row["id"], letter_path.relative_to(BASE_DIR).as_posix())
                logger.info("Lettre générée pour #%d (%s) -> %s", row["id"], row["title"], letter_path)
            except Exception as exc:
                logger.error("Échec lettre offre #%d (%s) : %s", row["id"], row["title"], exc)

        _write_index(repo, settings.letters_dir)
    finally:
        repo.close()


if __name__ == "__main__":
    run_generate_letters()
