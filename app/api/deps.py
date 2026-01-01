from concurrent.futures import ThreadPoolExecutor
from fastapi import Request

from app.db.neo4j_client import Neo4jClient
from app.services.resume_service import ResumeService
from app.llm.base import LLMClient
from app.llm.factory import get_llm_client

def get_neo4j_client(request: Request) -> Neo4jClient:
    return request.app.state.neo4j

def get_resume_executor(request: Request) -> ThreadPoolExecutor:
    return request.app.state.resume_executor

def get_active_llm() -> LLMClient:
    return get_llm_client()

def get_resume_service(request: Request) -> ResumeService:
    neo4j = get_neo4j_client(request)
    executor = get_resume_executor(request)
    llm = get_active_llm()
    return ResumeService(neo4j=neo4j, llm=llm, executor=executor)

def get_active_llm(request: Request):
    return request.app.state.llm