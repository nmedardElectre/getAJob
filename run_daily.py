from datetime import date
import logging
from pathlib import Path
import sys

from config.settings import BASE_DIR

STATE_FILE = BASE_DIR / "data" / "last_run.txt"
LOG_FILE = BASE_DIR / "data" / "logs" / "run_daily.log"


def _setup_logging() -> logging.Logger:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger("job_tracker.daily")


def _already_ran_today(today_str: str) -> bool:
    if not STATE_FILE.exists():
        return False
    return STATE_FILE.read_text(encoding="utf-8").strip() == today_str


def _mark_ran_today(today_str: str) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(today_str, encoding="utf-8")


def main() -> int:
    force = "--force" in sys.argv[1:]
    logger = _setup_logging()
    today_str = date.today().isoformat()

    if not force and _already_ran_today(today_str):
        logger.info("Déjà exécuté aujourd'hui (%s). Utilisez --force pour relancer.", today_str)
        return 0

    from generate_letters import run_generate_letters
    from main import run_daily_lot1

    logger.info("=== Démarrage du run quotidien (%s) ===", today_str)
    try:
        run_daily_lot1()
        run_generate_letters()
    except Exception:
        logger.exception("Échec du run quotidien (%s).", today_str)
        return 1

    _mark_ran_today(today_str)
    logger.info("=== Run quotidien terminé avec succès (%s) ===", today_str)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
