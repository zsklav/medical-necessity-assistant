"""Central configuration, loaded from environment / .env (see .env.example)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://localhost:5432/medical_necessity"

    # The reasoning layer runs on Google Gemini (free tier). The answer is
    # constrained to a Pydantic schema (see app/reasoning/schemas.py), so the
    # 6 answer-quality rules are enforced by the response *shape*, not by trust.
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # How many guideline chunks the retriever returns. Kept small on purpose:
    # Rule 3 demands tight, precise retrieval — not a broad dump into the prompt.
    retrieval_top_k: int = 6

    # Candidates pulled from full-text search BEFORE supersession re-ranking.
    # We over-fetch, re-rank (1997 vs 2021), then keep the top `retrieval_top_k`.
    retrieval_candidate_k: int = 24


settings = Settings()
