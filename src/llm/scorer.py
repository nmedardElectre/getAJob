from src.llm.client import StructuredLlmClient
from src.models import JobScoringResult

SYSTEM_PROMPT = """Tu es un évaluateur objectif d'offres d'emploi pour un candidat.
Évalue l'adéquation réelle entre le profil du candidat et l'offre fournie.
Ne présume jamais de compétences ou d'expériences absentes du profil.
Si une contrainte explicite du candidat (zone géographique, télétravail, salaire, secteur)
est clairement incompatible, renseigne `constraint_alert` et privilégie `decision = "rejected"`.
"""


class JobScorer:
    def __init__(self, client: StructuredLlmClient, cv_text: str, context_text: str, threshold: int) -> None:
        self.client = client
        self.cv_text = cv_text
        self.context_text = context_text
        self.threshold = threshold

    def score_offer(self, title: str, company: str | None, location: str | None, raw_text: str) -> JobScoringResult:
        user_prompt = (
            f"=== PROFIL CANDIDAT (CV) ===\n{self.cv_text}\n\n"
            f"=== CONTRAINTES & CONTEXTE ===\n{self.context_text}\n\n"
            f"=== OFFRE À ÉVALUER ===\n"
            f"Titre : {title}\n"
            f"Entreprise : {company or 'Non précisée'}\n"
            f"Lieu : {location or 'Non précisé'}\n"
            f"Description :\n{raw_text[:6000]}"
        )
        result = self.client.generate_structured(SYSTEM_PROMPT, user_prompt, JobScoringResult)
        if result.match_score < self.threshold or result.constraint_alert:
            return result.model_copy(update={"decision": "rejected"})
        return result.model_copy(update={"decision": "shortlisted"})