from functools import lru_cache

from app.ai.base import AIProvider
from app.config import get_settings


@lru_cache
def get_provider() -> AIProvider:
    name = get_settings().ai_provider
    if name == "mock":
        from app.ai.mock_provider import MockProvider

        return MockProvider()
    raise ValueError(f"Unknown AI_PROVIDER '{name}'. Only 'mock' is available.")
