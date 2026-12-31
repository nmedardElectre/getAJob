from datetime import datetime, timezone
import hashlib
from pathlib import Path
import sqlite3
from src.models import JobOfferInput, JobScoringResult


def canonicalize_url(url: str) -> str:
    clean = url.strip().split("#", 1)[0]
    if "?" in clean:
        base, query = clean.split("?", 1)
        kept = [
            p for p in query.split("&")
            if p and not p.lower().startswith(("utm_", "ref=", "fbclid=", "gclid="))
        ]
        clean = f"{base}?{'&'.join(kept)}" if kept else base
    return clean


def compute_url_hash(url: str) -> str:
    return hashlib.sha256(canonicalize_url(url).encode("utf-8")).hexdigest()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobRepository:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")

    def init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS job_offers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url_hash TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT,
                location TEXT,
                published_at TEXT,
                fetched_at TEXT NOT NULL,
                raw_text TEXT NOT NULL,
                match_score INTEGER,
                decision TEXT NOT NULL DEFAULT 'new',
                score_rationale TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_offers_decision
            ON job_offers(decision, match_score DESC);

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                offer_id INTEGER NOT NULL UNIQUE REFERENCES job_offers(id) ON DELETE CASCADE,
                status TEXT NOT NULL DEFAULT 'draft_ready',
                applied_at TEXT,
                last_followup_at TEXT,
                followup_count INTEGER NOT NULL DEFAULT 0,
                next_followup_due TEXT,
                draft_letter_path TEXT,
                draft_followup_path TEXT,
                notes TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    def insert_if_new(self, offer: JobOfferInput) -> bool:
        url_hash = compute_url_hash(offer.url)
        now = utc_now_iso()
        with self.conn:
            cursor = self.conn.execute(
                """
                INSERT OR IGNORE INTO job_offers (
                    url_hash, url, source, title, company, location,
                    published_at, fetched_at, raw_text, decision, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', ?)
                """,
                (
                    url_hash,
                    canonicalize_url(offer.url),
                    offer.source,
                    offer.title.strip(),
                    offer.company.strip() if offer.company else None,
                    offer.location.strip() if offer.location else None,
                    offer.published_at,
                    now,
                    offer.raw_text.strip(),
                    now,
                ),
            )
            return cursor.rowcount == 1

    def get_pending_offers(self, limit: int = 50) -> list[sqlite3.Row]:
        cursor = self.conn.execute(
            """
            SELECT id, url, source, title, company, location, raw_text
            FROM job_offers
            WHERE decision = 'new'
            ORDER BY id ASC
            LIMIT ?
            """,
            (limit,),
        )
        return cursor.fetchall()

    def update_scoring(self, offer_id: int, result: JobScoringResult) -> None:
        with self.conn:
            self.conn.execute(
                """
                UPDATE job_offers
                SET match_score = ?, decision = ?, score_rationale = ?
                WHERE id = ?
                """,
                (result.match_score, result.decision, result.rationale, offer_id),
            )

    def get_shortlisted_offers(self, min_score: int) -> list[sqlite3.Row]:
        cursor = self.conn.execute(
            """
            SELECT title, company, location, match_score, score_rationale, url
            FROM job_offers
            WHERE decision = 'shortlisted' AND match_score >= ?
            ORDER BY match_score DESC, id DESC
            """,
            (min_score,),
        )
        return cursor.fetchall()

    def get_offers_needing_letter(self, min_score: int) -> list[sqlite3.Row]:
        cursor = self.conn.execute(
            """
            SELECT o.id, o.url, o.title, o.company, o.location, o.raw_text,
                   o.match_score, o.score_rationale
            FROM job_offers o
            LEFT JOIN applications a ON a.offer_id = o.id
            WHERE o.decision = 'shortlisted' AND o.match_score >= ?
              AND (a.id IS NULL OR a.draft_letter_path IS NULL)
            ORDER BY o.match_score DESC, o.id DESC
            """,
            (min_score,),
        )
        return cursor.fetchall()

    def save_letter_path(self, offer_id: int, letter_path: str) -> None:
        now = utc_now_iso()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO applications (offer_id, draft_letter_path, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(offer_id) DO UPDATE
                SET draft_letter_path = excluded.draft_letter_path, updated_at = excluded.updated_at
                """,
                (offer_id, letter_path, now),
            )

    def get_letters_for_index(self) -> list[sqlite3.Row]:
        cursor = self.conn.execute(
            """
            SELECT o.title, o.company, o.location, o.match_score, o.url,
                   a.status, a.draft_letter_path
            FROM applications a
            JOIN job_offers o ON o.id = a.offer_id
            WHERE a.draft_letter_path IS NOT NULL
            ORDER BY o.match_score DESC, o.id DESC
            """
        )
        return cursor.fetchall()

    def close(self) -> None:
        self.conn.close()