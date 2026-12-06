"""Configurazione da variabili d'ambiente (prefisso IIP_). Nessun segreto nel codice."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from iip.dal.contracts import Domain

# Ordine di preferenza delle fonti per dominio: la prima e' la primaria, le altre di riserva.
DEFAULT_ROUTING: dict[Domain, list[str]] = {
    Domain.FUNDAMENTALS_US: ["sec_edgar"],
    Domain.PRICES_US: ["tiingo"],
    Domain.MACRO_US: ["fred"],
    Domain.FX: ["ecb_exr"],
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="IIP_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://iip:iip@localhost:5432/iip"
    sec_user_agent: str = ""
    fred_api_key: str = ""
    tiingo_token: str = ""
    routing: dict[Domain, list[str]] = Field(default_factory=lambda: dict(DEFAULT_ROUTING))
