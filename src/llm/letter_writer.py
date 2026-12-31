import logging
from src.llm.client import StructuredLlmClient

logger = logging.getLogger("job_tracker.letters")

NO_RESEARCH_NOTE = (
    "Aucune recherche web disponible. N'avance aucun fait sur l'entreprise "
    "au-delà de ce que dit l'annonce."
)

RESEARCH_SYSTEM_PROMPT = """Tu prépares une candidature. Fais une recherche web sur l'entreprise indiquée.
Résume en 8 à 12 lignes factuelles ce qui peut nourrir une lettre de motivation : activité, produits,
actualités récentes, valeurs ou projets, technologies utilisées. N'invente rien : si tu ne trouves rien
de fiable sur cette entreprise, dis-le en une phrase. Pas de mise en forme décorative."""

LETTER_SYSTEM_PROMPT = """Tu rédiges une lettre de motivation au nom du candidat, en répondant à une offre précise.

Fond
- Appuie-toi uniquement sur le CV et le contexte fournis. N'invente aucune expérience, chiffre ou compétence.
- Ne recopie aucune phrase du contexte ni des lettres d'exemple : reformule tout avec tes propres mots.
- Choisis 2 ou 3 réalisations ou angles différents selon l'offre qui répondent vraiment aux besoins du poste, sans répéter systématiquement le même projet ni le même plan.
- Utilise les notes de recherche sur l'entreprise seulement si elles sont fiables et utiles, sans les réciter.
- Écris dans la langue de l'offre.
- Longueur : 250 à 350 mots. Texte seul, prêt à être collé : pas de titre, pas de commentaire, pas de crochets.

Format commun (obligatoire, adapté à la langue de l'offre)
- Formule d'appel sobre (ex. « Madame, Monsieur, » ou « Dear Hiring Team, »).
- Corps de la lettre en paragraphes fluides.
- Formule de politesse sobre, sans obséquiosité.
- Signature finale : « Nicolas Medard ».

Style : le texte doit se lire comme écrit par une personne, pas par une machine
- Première personne, ton direct et sincère, phrases de longueurs variées, quelques phrases courtes.
- Pas de listes à puces, pas de gras, pas de tirets cadratins.
- Expressions strictement bannies : « ravi » (ex. « Je serais ravi d'échanger »), « Au-delà de »,
  « je me permets de », « passionné par », « dynamique et motivé », « au sein de votre entreprise »,
  « force de proposition », « n'hésitez pas à », « I would be delighted », « Beyond ».
- Pas de superlatifs ni de flatterie sur l'entreprise. Une phrase précise vaut mieux que trois générales.
- Ouvre sur quelque chose de spécifique à l'offre ou à l'entreprise, pas sur « Actuellement à la recherche ».
- Imite le style (rythme, vocabulaire, ton) des lettres d'exemple fournies, sans en recopier de phrases.
"""


class LetterWriter:
    def __init__(
        self,
        client: StructuredLlmClient,
        cv_text: str,
        context_text: str,
        sample_letters: list[str],
    ) -> None:
        self.client = client
        self.cv_text = cv_text
        self.context_text = context_text
        self.sample_letters = sample_letters
        self._search_available = True

    def research_company(self, company: str | None, title: str, location: str | None) -> str:
        if not company:
            return "Entreprise non précisée dans l'annonce."
        if not self._search_available:
            return NO_RESEARCH_NOTE
        prompt = f"Entreprise : {company}\nPoste visé : {title}\nLieu : {location or 'non précisé'}"
        try:
            return self.client.generate_text(RESEARCH_SYSTEM_PROMPT, prompt, use_search=True)
        except Exception as exc:
            # Quota de recherche web indisponible : inutile d'insister pour les offres suivantes
            logger.warning("Recherche web indisponible (%s), lettres écrites sans elle.", type(exc).__name__)
            self._search_available = False
            return NO_RESEARCH_NOTE

    def write_letter(
        self,
        title: str,
        company: str | None,
        location: str | None,
        raw_text: str,
        research: str,
        rationale: str | None,
    ) -> str:
        samples = "\n\n---\n\n".join(self.sample_letters) or "(aucune lettre d'exemple fournie)"
        prompt = (
            f"=== CV ===\n{self.cv_text}\n\n"
            f"=== CONTEXTE & CONTRAINTES ===\n{self.context_text}\n\n"
            f"=== LETTRES D'EXEMPLE (style à imiter) ===\n{samples}\n\n"
            f"=== NOTES SUR L'ENTREPRISE ===\n{research}\n\n"
            f"=== ANALYSE D'ADÉQUATION (points forts / écarts) ===\n{rationale or 'non disponible'}\n\n"
            f"=== OFFRE ===\n"
            f"Titre : {title}\n"
            f"Entreprise : {company or 'Non précisée'}\n"
            f"Lieu : {location or 'Non précisé'}\n"
            f"Description :\n{raw_text[:6000]}"
        )
        return self.client.generate_text(LETTER_SYSTEM_PROMPT, prompt)
