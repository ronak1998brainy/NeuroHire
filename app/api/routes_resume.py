from typing import List

from fastapi import APIRouter, Depends, File, Header, HTTPException, Request, UploadFile
from fastapi.security import HTTPBearer

from app.api.deps import get_active_llm, get_neo4j_client, get_resume_service
from app.chat.deepseek_chat import ChatLLMService
from app.chat.graph_query import ChatGraphService
from app.db.neo4j_client import Neo4jClient
from app.llm.base import LLMClient
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    CreateHRRequest,
    HRUserInfo,
    JDMatchRequest,
    JDMatchResponse,
    JDMatchResult,
    JDMatchScoreBreakdown,
    LoginRequest,
    LoginResponse,
)
from app.security.auth_deps import require_admin, require_hr
from app.security.jwt import create_access_token
from app.security.redis_sessions import get_session_store, login_rate_limit
from app.services.jd_match_service import score_candidate
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/resumes", tags=["resumes"])


def get_resume_service(request: Request) -> ResumeService:
    return ResumeService(
        neo4j=request.app.state.neo4j,
        llm=request.app.state.llm,
        executor=request.app.state.resume_executor,
    )


def get_chat_llm_service() -> ChatLLMService:
    return ChatLLMService()

@router.post("/auth/login", response_model=LoginResponse)
async def login(
    body: LoginRequest,
    request: Request,
    neo4j: Neo4jClient = Depends(get_neo4j_client),
    store=Depends(get_session_store)
):
    ip = request.headers.get("x-forwarded-for", request.client.host or "127.0.0.1").split(",")[0].strip()
    login_rate_limit(store.redis, ip)
    
    user = neo4j.authenticate_user(body.email, body.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    session_id = store.create_session(user)
    
    # FIXED: Pass dict payload to JWT (matches jwt.py)
    payload = {
        **user,
        "session_id": session_id
    }
    token = create_access_token(payload)
    
    return LoginResponse(
        user_id=user["user_id"],
        email=user["email"],
        role=user["role"],
        tenant_id=user["tenant_id"],
        access_token=token,
        token_type="bearer"
    )



from fastapi import Header, Request, Depends

@router.post("/auth/logout", dependencies=[Depends(HTTPBearer())])
async def logout(
    request: Request,
    authorization: str = Header(None, alias="Authorization"),
    
):
    if not authorization or not authorization.startswith("Bearer "):
        return {"status": "no token provided"}
    
    token = authorization[7:]  # Strip "Bearer "
    try:
        from app.security.jwt import decode_access_token
        payload = decode_access_token(token)
        session_id = payload.get("session_id")
        if session_id:
            store = get_session_store()
            store.revoke_session(session_id)
            return {"status": "logged out"}
        return {"status": "no session in token"}
    except Exception:
        return {"status": "invalid token"}


@router.post("/admin/hr/create", response_model=HRUserInfo)
async def admin_create_hr(
    body: CreateHRRequest,
    admin: dict = Depends(require_admin),
    neo4j: Neo4jClient = Depends(get_neo4j_client),
):
    created = neo4j.create_hr_user(body.email, body.password, body.tenant_id, role=body.role)
    if not created:
        raise HTTPException(status_code=500, detail="Failed to create HR user")
    return HRUserInfo(**created)


@router.post("/process")
async def process_resumes(
    files: List[UploadFile] = File(...),
    hr: dict = Depends(require_hr),
    service: ResumeService = Depends(get_resume_service)
):
    if not files:
        raise HTTPException(400, "No files")
    for file in files:
        if file.size > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(413, "File too large")
        if not file.content_type.startswith('application/pdf'):
            raise HTTPException(400, "PDF only")
    return service.process_multiple_resumes(files, hr['tenant_id'])



@router.post("/filter-by-skills")
async def filter_by_skills(
    body: dict,
    hr: dict = Depends(require_hr),
    neo4j: Neo4jClient = Depends(get_neo4j_client),
):
    skills = body.get("skills", [])
    if not skills:
        return []
    return neo4j.query_resumes_by_skills(skills, tenant_id=hr["tenant_id"])


@router.post("/match-by-jd", response_model=JDMatchResponse)
async def match_by_jd(
    body: JDMatchRequest,
    hr: dict = Depends(require_hr),
    neo4j: Neo4jClient = Depends(get_neo4j_client),
    llm: LLMClient = Depends(get_active_llm),
):
    tenant_id = hr["tenant_id"]

    req = llm.extract_jd_requirements(body.job_description)
    must = req.get("must_have_skills", []) or []
    nice = req.get("nice_to_have_skills", []) or []
    min_yoe = float(req.get("min_yoe", 0.0) or 0.0)

    candidates = neo4j.fetch_candidates_for_jd_match(tenant_id=tenant_id)

    scored: List[JDMatchResult] = []
    for c in candidates:
        score, explain = score_candidate(c, must, nice, min_yoe)

        # optional hard-gate
        if must and len(explain["matched_must_have"]) == 0:
            continue

        scored.append(
            JDMatchResult(
                email=c["email"],
                name=c.get("name") or "Unknown",
                resume_id=c["resume_id"],
                total_yoe=float(c.get("total_yoe") or 0.0),
                score=score,
                matched_must_have=explain["matched_must_have"],
                missing_must_have=explain["missing_must_have"],
                matched_nice_to_have=explain["matched_nice_to_have"],
                breakdown=JDMatchScoreBreakdown(**explain["breakdown"]),
            )
        )

    scored.sort(key=lambda x: x.score, reverse=True)
    top = scored[: body.top_k]

    return JDMatchResponse(
        tenant_id=tenant_id,
        extracted_must_have=must,
        extracted_nice_to_have=nice,
        extracted_min_yoe=min_yoe,
        results=top,
    )


@router.post("/candidate-chat", response_model=ChatResponse)
async def chat_about_candidate(
    request: Request,
    body: ChatRequest,
    hr: dict = Depends(require_hr),
    llm: ChatLLMService = Depends(get_chat_llm_service),
):
    graph = ChatGraphService(driver=request.app.state.neo4j.driver, tenant_id=hr["tenant_id"])
    # graph = ChatGraphService(driver=request.app.state.neo4j.driver, tenant_id=hr["tenant_id"])

    profile = graph.get_candidate_profile(body.email)

    if not profile or not profile.get("candidate"):
        raise HTTPException(status_code=404, detail="Candidate not found")

    answer = llm.answer_about_candidate(profile, body.question)
    return ChatResponse(email=body.email, answer=answer)
