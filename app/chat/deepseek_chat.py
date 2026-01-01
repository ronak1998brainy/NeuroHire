import json
from typing import Dict, Any

from openai import OpenAI
from app.config.settings import get_settings

CHAT_MODEL = "deepseek-chat"

SYSTEM_INSTRUCTIONS = """
You are an HR assistant answering questions about ONE specific candidate.

You will receive a JSON candidate_profile and a user_question.

Rules:
- Answer ONLY using the candidate_profile.
- If the answer is missing, say: "Not mentioned in resume."
- Prefer short bullet points.
- When answering, reference the exact fields you used (skills_by_category, experiences, projects, education, certifications, candidate summary).
""".strip()


class ChatLLMService:
    def __init__(self) -> None:
        settings = get_settings()
        self.client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url="https://api.deepseek.com",
        )
        self.model = CHAT_MODEL

    def answer_about_candidate(self, candidate_profile: Dict[str, Any], user_question: str) -> str:
        profile_json = json.dumps(candidate_profile, ensure_ascii=False, indent=2)

        try:
            response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTIONS},
                {"role": "user", "content": f"CANDIDATE PROFILE (JSON):\n{profile_json}"},
                {"role": "user", "content": f"QUESTION: {user_question}"}
            ],
            max_tokens=8000,  # Highest safe for chat model output [web:20]
            stream=False,
        )
            return (response.choices[0].message.content or "No response generated").strip()
        except Exception as e:
            return f"LLM error: {str(e)}"
