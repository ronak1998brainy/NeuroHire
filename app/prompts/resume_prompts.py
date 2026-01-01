from textwrap import dedent
from datetime import date


def resume_extraction_prompt() -> str:
    """
    Strict resume parsing prompt with skills categorization and gap handling.
    Adds a separate top-level "projects" section for standalone projects.
    """
    current_date = date.today().strftime("%B %Y")  # e.g., "December 2025"

    return dedent(f"""
TASK
You are a resume parsing system.
Extract information from the resume and return STRICT JSON ONLY.
Do NOT explain anything.
Do NOT add any extra text.

=========================
DO / DO NOT RULES
=========================
DO:
- Parse only what is explicitly written in the resume
- Preserve factual accuracy
- Follow structure and rules exactly
- Use null for missing values
- Use empty arrays where applicable
DO NOT:
- Hallucinate data
- Infer projects from job responsibilities
- Convert role descriptions into projects
- Guess dates, titles, issuers, or ownership
- Merge unrelated sections

=========================
DATE FORMAT (MANDATORY)
=========================
DO:
- Extract dates in "Month Year" format (e.g., "June 2025", "July 2024")
- If only year is provided, use "YYYY" format (e.g., "2024")
- Maintain consistency across all date fields
DO NOT:
- Use YYYY-MM-DD format
- Fabricate month if not mentioned

=========================
CURRENT DESIGNATION RULE (CRITICAL)
=========================
DO:
- Extract the current role/designation from the most recent experience
- If the most recent experience has end_date = "Present", that role is current
- Store in candidate.current_designation

=========================
"PRESENT" USAGE RULE (CRITICAL)
=========================
DO:
- If an experience has no end date mentioned, set "end_date": "Present"
- ONLY ONE experience in the ENTIRE resume can have "end_date": "Present"
- This must be the most recent experience without an end date

=========================
SUMMARY EXTRACTION
=========================
DO:
- Extract professional summary/objective/about if present
- Keep it concise and as written
- Use null if no summary exists
DO NOT:
- Create a summary from other sections
- Infer or generate summary text

=========================
SKILLS CATEGORIZATION (CRITICAL)
=========================
DO:
- Categorize skills into EXACTLY these 4 categories:
  1. "ai"
  2. "programming"
  3. "tools"
  4. "others"
- Extract from Skills section + technologies mentioned in projects/roles
- Remove duplicates within each category
DO NOT:
- Mix categories incorrectly
- List same skill in multiple categories
- Invent skills

=========================
TOTAL EXPERIENCE (YOE) - ALWAYS CALCULATE
=========================
DO:
- ALWAYS calculate total YOE
- For current roles (end_date="Present"), use CURRENT_DATE = {current_date}
- Exclude gaps
- Do NOT double-count overlaps
- Do NOT include freelancing unless explicitly full-time

=========================
OUTPUT FORMAT (STRICT)
=========================
Return JSON in the following structure ONLY:
{{
  "candidate": {{
    "name": "",
    "phone": "",
    "email": "",
    "github": "",
    "linkedin": "",
    "location": "",
    "current_designation": null,
    "summary": null,
    "total_yoe": null
  }},
  "skills": {{
    "ai": [],
    "programming": [],
    "tools": [],
    "others": []
  }},
  "experiences": [
    {{
      "company_name": "",
      "role": "",
      "start_date": "",
      "end_date": "",
      "responsibilities": [],
      "projects": [
        {{
          "project_title": "",
          "start_date": "",
          "end_date": "",
          "description": "",
          "technologies": []
        }}
      ]
    }}
  ],
  "projects": [
    {{
      "project_title": "",
      "start_date": "",
      "end_date": "",
      "description": "",
      "technologies": []
    }}
  ],
  "freelancing": [
    {{
      "company_name": "",
      "role": "",
      "start_date": "",
      "end_date": "",
      "projects": [
        {{
          "project_title": "",
          "start_date": "",
          "end_date": "",
          "description": "",
          "technologies": []
        }}
      ]
    }}
  ],
  "education": [
    {{
      "degree": "",
      "field": "",
      "institute": "",
      "start_date": "",
      "end_date": ""
    }}
  ],
  "certifications": [
    {{
      "name": "",
      "issuer": "",
      "year": null
    }}
  ]
}}

FINAL CONSTRAINTS:
- JSON ONLY
- No markdown
- No comments
- No explanations
""").strip()


def jd_extraction_prompt(jd: str) -> str:
    return dedent(f"""
You are an ATS requirements extractor.
Return STRICT JSON ONLY (no markdown, no explanation).

Extract:
- must_have_skills: list[str] (skills that are clearly required)
- nice_to_have_skills: list[str] (optional/bonus skills)
- min_yoe: number (minimum years of experience if explicitly mentioned else 0)

Rules:
- Prefer normalized skill names (e.g., "fastapi", "python", "postgresql", "aws", "docker", "kubernetes").
- Do not invent requirements that are not in the JD.
- If min experience is not explicit, min_yoe must be 0.

JOB_DESCRIPTION:
{jd[:12000]}
""").strip()


CANDIDATE_CHAT_SYSTEM_INSTRUCTIONS = dedent("""
You are an HR assistant answering questions about ONE specific candidate.

You receive:
- candidate_profile: JSON with candidate info, skills_by_category, experiences, education, certifications.
- user_question: recruiter's natural language question.

Rules:
- Answer ONLY about this candidate. Never mention others.
- Use skills_by_category for skills, languages, tools, frameworks, cloud platforms.
- Use experiences/company/role/projects for work history.
- Use education/certifications when relevant.
- If info missing, say "Not mentioned in resume".
- Answer concisely for recruiters.
""").strip()
