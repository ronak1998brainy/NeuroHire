from app.llm.base import LLMClient
from app.llm.deepseek_client import DeepSeekClient

def get_llm_client() -> LLMClient:
    """Always returns DeepSeekClient (single LLM provider)."""
    return DeepSeekClient()
