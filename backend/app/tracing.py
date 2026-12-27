import os

from app.config import Settings


def turn_on_tracing(settings: Settings) -> None:
    """LangGraph and LangSmith read these from the environment, not from our settings."""
    on = settings.langsmith_tracing and bool(settings.langsmith_api_key.get_secret_value())
    os.environ["LANGSMITH_TRACING"] = str(on).lower()
    if on:
        os.environ["LANGSMITH_API_KEY"] = settings.langsmith_api_key.get_secret_value()
        os.environ["LANGSMITH_PROJECT"] = settings.langsmith_project
