"""Settings. Every limit can be changed in .env, for example RUN__MAX_SEARCHES=8."""

from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).parents[1] / ".env"


class RunLimits(BaseModel):
    """The most one question may use."""

    model_config = ConfigDict(frozen=True)

    max_findings: int = Field(default=3, ge=2)
    max_searches: int = Field(default=10, ge=1)
    max_extra_rounds: int = Field(default=1, ge=0)
    max_ai_calls: int = Field(default=25, ge=1)
    max_retries: int = Field(default=2, ge=0)
    max_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    max_cost_usd: Decimal = Field(default=Decimal("0.05"), gt=0)

    # Kept back from the research so the judge, the writer and the sentence check can always finish.
    # Each gets this much, for one call and all its retries.
    reserved_seconds: float = Field(default=20, ge=0, allow_inf_nan=False)
    reserved_cost_usd: Decimal = Field(default=Decimal("0.007"), ge=0)

    @property
    def reserved_ai_calls(self) -> int:
        """One call and all its retries."""
        return 1 + self.max_retries

    @model_validator(mode="after")
    def _leaves_room_for_research(self) -> "RunLimits":
        # Lead agent, then one research and one skeptic agent per finding.
        first_round_calls = 1 + 2 * self.max_findings
        if self.max_searches < first_round_calls:
            raise ValueError(
                f"max_searches must be at least {first_round_calls} for this plan size"
            )
        if self.max_ai_calls < first_round_calls + 3 * self.reserved_ai_calls:
            raise ValueError("max_ai_calls is too low to research, judge, write and check")
        if self.max_seconds <= 3 * self.reserved_seconds:
            raise ValueError("max_seconds leaves no time for research")
        if self.max_cost_usd <= 3 * self.reserved_cost_usd:
            raise ValueError("max_cost_usd leaves no money for research")
        return self


class SiteLimits(BaseModel):
    """The most the whole site may use."""

    model_config = ConfigDict(frozen=True)

    questions_per_user: int = Field(default=5, ge=0)
    questions_per_hour: int = Field(default=10, ge=0)
    max_cost_usd_per_day: Decimal = Field(default=Decimal("1.00"), ge=0)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_nested_delimiter="__", extra="ignore")

    run: RunLimits = RunLimits()
    site: SiteLimits = SiteLimits()

    openai_api_key: SecretStr = SecretStr("")
    anthropic_api_key: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")

    langsmith_tracing: bool = False
    langsmith_api_key: SecretStr = SecretStr("")
    langsmith_project: str = "multi-agent-research"

    # The judge and the sentence check come from another company than the agents they check.
    agent_model: str = "gpt-6-luna"
    checker_model: str = "claude-haiku-5-5"
    call_timeout_seconds: float = Field(default=40, gt=0)
    pages_per_search: int = Field(default=5, ge=1, le=20)
