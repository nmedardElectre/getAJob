from pathlib import Path
from src.models import JobOfferInput, JobScoringResult
from src.tracker.db import JobRepository, canonicalize_url, compute_url_hash


def _make_offer(
    *,
    url: str = "https://jobs.example.org/postes/123",
    title: str = "Chef de projet IT",
    company: str | None = "Acme",
    location: str | None = "Genève",
    source: str = "rss_test",
    raw_text: str = "Description de poste.",
) -> JobOfferInput:
    return JobOfferInput(
        source=source,
        url=url,
        title=title,
        company=company,
        location=location,
        published_at="2026-12-07T08:00:00Z",
        raw_text=raw_text,
    )


def test_canonicalize_url_strips_tracking_params_and_fragments():
    raw_url = (
        "  https://jobs.example.org/offres/42"
        "?utm_source=newsletter&utm_medium=email&ref=board&page=2&gclid=xyz#section-apply  "
    )
    assert canonicalize_url(raw_url) == "https://jobs.example.org/offres/42?page=2"


def test_repository_deduplicates_equivalent_urls(tmp_path: Path):
    print(tmp_path)
    db_path = tmp_path / "test_apps.db"
    repo = JobRepository(db_path)
    repo.init_schema()

    try:
        offer_1 = _make_offer(url="https://jobs.example.org/role/9?utm_source=rss")
        offer_2 = _make_offer(
            url="https://jobs.example.org/role/9?utm_campaign=digest#top",
            title="Titre modifié sur même URL canonique",
        )

        inserted_1 = repo.insert_if_new(offer_1)
        inserted_2 = repo.insert_if_new(offer_2)

        assert inserted_1 is True
        assert inserted_2 is False

        pending = repo.get_pending_offers()
        assert len(pending) == 1
        assert pending[0]["title"] == "Chef de projet IT"

        expected_hash = compute_url_hash("https://jobs.example.org/role/9")
        row = repo.conn.execute(
            "SELECT url, url_hash FROM job_offers WHERE id = ?",
            (pending[0]["id"],),
        ).fetchone()
        assert row["url"] == "https://jobs.example.org/role/9"
        assert row["url_hash"] == expected_hash
    finally:
        repo.close()


def test_repository_scoring_update_and_shortlist_filtering(tmp_path: Path):
    db_path = tmp_path / "test_scoring_db.sqlite"
    repo = JobRepository(db_path)
    repo.init_schema()

    try:
        repo.insert_if_new(_make_offer(url="https://example.org/j1", title="Offre moyenne"))
        repo.insert_if_new(_make_offer(url="https://example.org/j2", title="Offre très forte"))
        repo.insert_if_new(_make_offer(url="https://example.org/j3", title="Offre excellente"))

        pending = repo.get_pending_offers()
        assert len(pending) == 3

        repo.update_scoring(
            pending[0]["id"],
            JobScoringResult(
                match_score=65,
                decision="rejected",
                strengths=["Python"],
                gaps=["Expérience domaine"],
                constraint_alert=None,
                rationale="Sous le seuil.",
            ),
        )
        repo.update_scoring(
            pending[1]["id"],
            JobScoringResult(
                match_score=78,
                decision="shortlisted",
                strengths=["Gestion de projet", "Automatisation"],
                gaps=[],
                constraint_alert=None,
                rationale="Bonne adéquation.",
            ),
        )
        repo.update_scoring(
            pending[2]["id"],
            JobScoringResult(
                match_score=92,
                decision="shortlisted",
                strengths=["Cadrage", "Python", "Pilotage"],
                gaps=[],
                constraint_alert=None,
                rationale="Adéquation très élevée.",
            ),
        )

        # Plus aucune offre en statut 'new'
        assert repo.get_pending_offers() == []

        # Seuil à 75 : seules les offres >= 75 remontent, triées par score décroissant
        shortlisted = repo.get_shortlisted_offers(min_score=75)
        assert [row["title"] for row in shortlisted] == ["Offre excellente", "Offre très forte"]
        assert [row["match_score"] for row in shortlisted] == [92, 78]

        # Seuil relevé à 85 : seule l'offre à 92 reste retenue
        top_only = repo.get_shortlisted_offers(min_score=85)
        assert [row["title"] for row in top_only] == ["Offre excellente"]
    finally:
        repo.close()