from dataclasses import dataclass
from typing import Literal
from pydantic import BaseModel, Field


@dataclass(frozen=True)
class JobOfferInput:
    source: str
    url: str
    title: str
    company: str | None
    location: str | None
    published_at: str | None
    raw_text: str


class JobScoringResult(BaseModel):
    match_score: int = Field(ge=0, le=100, description="Adéquation globale au profil de 0 à 100")
    decision: Literal["shortlisted", "rejected"]
    strengths: list[str] = Field(default_factory=list, max_length=5)
    gaps: list[str] = Field(default_factory=list, max_length=5)
    constraint_alert: str | None = Field(
        default=None,
        description="Alerte si une contrainte explicite (lieu, remote, salaire, secteur) est violée",
    )
    rationale: str = Field(
        max_length=2000,
        description="Synthèse concise de l'évaluation en 2-3 phrases (environ 300-400 caractères max)",
    )