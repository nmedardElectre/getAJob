from pydantic import BaseModel
from src.llm.client import StructuredLlmClient
from src.llm.scorer import JobScorer
from src.models import JobScoringResult


class FakeStructuredClient(StructuredLlmClient):
    def __init__(self, preset_result: JobScoringResult) -> None:
        super().__init__(api_key="test-key", model="fake-model")
        self.preset_result = preset_result
        self.calls: list[tuple[str, str]] = []

    def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        schema: type[BaseModel],
    ):
        self.calls.append((system_prompt, user_prompt))
        return schema.model_validate(self.preset_result.model_dump())


def _build_scorer(preset: JobScoringResult, threshold: int = 70) -> tuple[JobScorer, FakeStructuredClient]:
    client = FakeStructuredClient(preset)
    scorer = JobScorer(
        client=client,
        cv_text="Profil orienté automatisation Python et gestion de projet.",
        context_text="Préférence télétravail hybride ou zone frontalière.",
        threshold=threshold,
    )
    return scorer, client


def test_scorer_shortlists_when_score_meets_threshold_without_alert():
    preset = JobScoringResult(
        match_score=70,
        decision="rejected",  # Même si le modèle propose 'rejected', le seuil >= 70 doit retenir l'offre
        strengths=["Python", "Organisation"],
        gaps=["Outil interne spécifique"],
        constraint_alert=None,
        rationale="Atteint exactement le seuil.",
    )
    scorer, client = _build_scorer(preset, threshold=70)

    result = scorer.score_offer(
        title="Chef de projet technique",
        company="Helvetia Tech",
        location="Genève",
        raw_text="Pilotage de projets et scripts Python.",
    )

    assert len(client.calls) == 1
    assert result.match_score == 70
    assert result.decision == "shortlisted"


def test_scorer_rejects_when_score_below_threshold():
    preset = JobScoringResult(
        match_score=69,
        decision="shortlisted",  # Le seuil < 70 doit forcer le rejet
        strengths=["Rigueur"],
        gaps=["Compétence métier manquante"],
        constraint_alert=None,
        rationale="Score juste sous le seuil.",
    )
    scorer, _ = _build_scorer(preset, threshold=70)

    result = scorer.score_offer(
        title="Analyste quantitatif",
        company="Banque X",
        location="Zurich",
        raw_text="Modélisation financière avancée.",
    )

    assert result.match_score == 69
    assert result.decision == "rejected"


def test_scorer_rejects_even_with_high_score_if_constraint_alert_is_set():
    preset = JobScoringResult(
        match_score=95,
        decision="shortlisted",
        strengths=["Compétences très alignées"],
        gaps=[],
        constraint_alert="Présentiel 5j/5 hors zone cible",
        rationale="Forte compatibilité technique mais contrainte bloquante.",
    )
    scorer, _ = _build_scorer(preset, threshold=70)

    result = scorer.score_offer(
        title="Lead Automation Engineer",
        company="Client Y",
        location="Paris",
        raw_text="100% sur site à Paris.",
    )

    assert result.match_score == 95
    assert result.constraint_alert == "Présentiel 5j/5 hors zone cible"
    assert result.decision == "rejected"