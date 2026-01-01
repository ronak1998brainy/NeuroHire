import json
import re
import logging
from typing import Any, Dict, List, Optional

from openai import OpenAI

from app.config.settings import get_settings
from app.prompts.resume_prompts import resume_extraction_prompt, jd_extraction_prompt

logger = logging.getLogger(__name__)


class DeepSeekClient:
    """DeepSeek API wrapper with robust JSON extraction."""

    def __init__(self, api_key: Optional[str] = None, model_name: Optional[str] = None) -> None:
        settings = get_settings()

        api_key = api_key or settings.deepseek_api_key
        if not api_key:
            raise ValueError("DeepSeek API key missing. Set DEEPSEEK_API_KEY in .env or pass api_key=")

        self.client = OpenAI(
            api_key=api_key,
            base_url="https://api.deepseek.com",
        )

        self.model = model_name or settings.deepseek_model_name
        logger.info(f"DeepSeek client initialized: {self.model}")

    @staticmethod
    def _parse_json_from_text(raw_text: str) -> Dict[str, Any]:
        raw_text = (raw_text or "").strip()

        # 1) Direct JSON
        try:
            return json.loads(raw_text)
        except Exception:
            pass

        # 2) Fenced JSON blocks
        fence_patterns = [
            r"```json\s*(\{.*?\})\s*```",
            r"```\s*(\{.*?\})\s*```",
        ]
        for pattern in fence_patterns:
            m = re.search(pattern, raw_text, re.DOTALL | re.IGNORECASE)
            if not m:
                continue
            try:
                return json.loads(m.group(1))
            except Exception:
                continue

        # 3) Last resort: first {...} blob
        m = re.search(r"(\{.*\})", raw_text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                pass

        raise ValueError(f"Unparseable JSON response (first 300 chars): {raw_text[:300]}")

    @staticmethod
    def _normalize_jd_requirements(obj: Dict[str, Any]) -> Dict[str, Any]:
        must = obj.get("must_have_skills", []) or []
        nice = obj.get("nice_to_have_skills", []) or []
        min_yoe = obj.get("min_yoe", 0) or 0

        def norm_list(xs: Any) -> List[str]:
            if not isinstance(xs, list):
                return []
            out: List[str] = []
            for x in xs:
                s = str(x).strip().lower()
                if s:
                    out.append(s)

            # de-dupe while preserving order
            seen = set()
            dedup: List[str] = []
            for s in out:
                if s not in seen:
                    seen.add(s)
                    dedup.append(s)
            return dedup

        try:
            min_yoe_f = float(min_yoe)
        except Exception:
            min_yoe_f = 0.0

        return {
            "must_have_skills": norm_list(must),
            "nice_to_have_skills": norm_list(nice),
            "min_yoe": max(0.0, min_yoe_f),
        }

    def extract_resume(self, resume_text: str) -> Dict[str, Any]:
        prompt = resume_extraction_prompt()
        content = f"{prompt}\n\nRESUME CONTENT:\n{(resume_text or '')[:8000]}"

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "Extract structured JSON from resumes."},
                {"role": "user", "content": content},
            ],
            stream=False,
            max_tokens=2000,
        )

        raw_text = (resp.choices[0].message.content or "").strip()
        parsed = self._parse_json_from_text(raw_text)

        # Optional: validate via Pydantic if ResumeExtract exists
        try:
            from app.models.schemas import ResumeExtract  # you added this
            validated = ResumeExtract.model_validate(parsed)
            return validated.model_dump()
        except Exception as e:
            logger.warning(f"Resume validation skipped/failed: {type(e).__name__}: {str(e)[:120]}")
            return parsed

    def extract_jd_requirements(self, jd_text: str) -> Dict[str, Any]:
        jd = (jd_text or "").strip()
        if len(jd) < 20:
            return {"must_have_skills": [], "nice_to_have_skills": [], "min_yoe": 0.0}

        prompt = jd_extraction_prompt()
        content = f"{prompt}\n\nJOB DESCRIPTION:\n{jd[:8000]}"

        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "Extract structured requirements from job descriptions."},
                {"role": "user", "content": content},
            ],
            stream=False,
            max_tokens=1200,
        )

        raw_text = (resp.choices[0].message.content or "").strip()
        parsed = self._parse_json_from_text(raw_text)
        return self._normalize_jd_requirements(parsed)
