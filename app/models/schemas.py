from typing import List, Optional, Dict
from pydantic import BaseModel, Field


# -------------------------
# Core candidate graph models
# -------------------------

class Candidate(BaseModel):
    name: str
    email: str
    total_yoe: float
    current_designation: str

    phone: Optional[str] = None
    location: Optional[str] = None
    github_url: Optional[str] = None
    linkedin_url: Optional[str] = None


class Project(BaseModel):
    project_name: str
    description: str


class Experience(BaseModel):
    company: str
    role: str
    start_year: Optional[int] = None
    end_year: Optional[int] = None
    projects: List[Project] = []


class Skill(BaseModel):
    name: str
    category: str


class Education(BaseModel):
    degree: str
    field: Optional[str] = None
    institute: str
    start_year: Optional[int] = None
    end_year: Optional[int] = None


class Certification(BaseModel):
    name: str
    issuer: Optional[str] = None
    year: Optional[str] = None


class ResumeGraphData(BaseModel):
    resume_id: str
    candidate: Candidate
    experiences: List[Experience] = []
    skills: List[Skill] = []
    education: List[Education] = []
    certifications: List[Certification] = []


# -------------------------
# Resume processing responses
# -------------------------

class ResumeProcessResult(BaseModel):
    resume_id: str
    email: str
    status: str


class ProcessResult(BaseModel):
    resume_id: str
    email: str
    status: str
    storage_dir: str
    resume_file: str
    parsed_json: str
 

# -------------------------
# Skill query (if used)
# -------------------------

class SkillQueryRequest(BaseModel):
    skills: List[str]
    min_years: float = 0.0


class SkillQueryResult(BaseModel):
    email: str
    name: str
    resume_id: str
    matched_skills: List[str]


# -------------------------
# Chat
# -------------------------

class ChatRequest(BaseModel):
    email: str
    question: str


class ChatResponse(BaseModel):
    email: str
    answer: str


# -------------------------
# JD match (single canonical version)
# -------------------------

class JDMatchRequest(BaseModel):
    job_description: str = Field(..., min_length=20)
    top_k: int = Field(20, ge=1, le=200)


class JDMatchScoreBreakdown(BaseModel):
    must_have_coverage: float
    nice_to_have_coverage: float
    yoe_score: float


class JDMatchResult(BaseModel):
    email: str
    name: str
    resume_id: str
    total_yoe: float
    score: float

    matched_must_have: List[str] = []
    missing_must_have: List[str] = []
    matched_nice_to_have: List[str] = []

    breakdown: JDMatchScoreBreakdown


class JDMatchResponse(BaseModel):
    tenant_id: str
    extracted_must_have: List[str] = []
    extracted_nice_to_have: List[str] = []
    extracted_min_yoe: float = 0.0
    results: List[JDMatchResult] = []


# -------------------------
# Auth / admin
# -------------------------

class LoginRequest(BaseModel):
    email: str
    password: str


class LoginResponse(BaseModel):
    user_id: str
    email: str
    role: str
    tenant_id: str

    access_token: str
    token_type: str = "bearer"


class CreateHRRequest(BaseModel):
    email: str
    password: str
    tenant_id: str
    role: str = "hr"  # "hr" | "admin"


class HRUserInfo(BaseModel):
    user_id: str
    email: str
    role: str
    tenant_id: str
    is_active: bool = True
# -------------------------

# Resume LLM output models
class ResumeCandidate(BaseModel):
    name: str = Field(..., max_length=200)
    email: str = Field(..., pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
    phone: Optional[str] = None
    github: Optional[str] = Field(None, pattern=r"^https?://github\.com/.*")
    linkedin: Optional[str] = Field(None, pattern=r"^https?://linkedin\.com/.*")
    location: Optional[str] = Field(None, max_length=100)
    summary: Optional[str] = Field(None, max_length=2000)
    current_designation: Optional[str] = Field(None, max_length=200)
    total_yoe: float = Field(0.0, ge=0)

class ResumeSkills(BaseModel):
    ai: List[str] = []
    programming: List[str] = []
    tools: List[str] = []
    others: List[str] = []

class ResumeExtract(BaseModel):
    candidate: ResumeCandidate
    skills: ResumeSkills
    experiences: List[Dict] = []
    projects: List[Dict] = []
    education: List[Dict] = []
    certifications: List[Dict] = []
