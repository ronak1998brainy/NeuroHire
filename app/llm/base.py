from __future__ import annotations

from typing import Any, Dict, Protocol


class LLMClient(Protocol):
    def extract_resume(self, resume_text: str) -> Dict[str, Any]:
        ...

    def extract_jd_requirements(self, jd_text: str) -> Dict[str, Any]:
        ...
