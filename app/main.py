from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from loguru import logger

from app.api.routes_resume import router as resume_router
from app.config.settings import get_settings
from app.db.neo4j_client import Neo4jClient
from app.security.redis_sessions import get_session_store
from app.llm.deepseek_pool import DeepSeekPool
@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
   

    app.state.neo4j = Neo4jClient()

    app.state.llm = DeepSeekPool(
        api_keys=settings.deepseek_api_keys(),
        model_name=settings.deepseek_model_name,
        per_key_concurrency=settings.llm_per_key_concurrency,
    )

     # In lifespan() after other init:
    try:
        store = get_session_store()
        store.redis.ping()
        logger.info("Redis session store ready")
    except Exception as e:
        logger.error(f"Redis unavailable: {e}")
        
    app.state.resume_executor = ThreadPoolExecutor(max_workers=settings.max_concurrent_resumes)

    # bootstrap admin
    if settings.bootstrap_admin_email and settings.bootstrap_admin_password:
        app.state.neo4j.ensure_bootstrap_admin(
            email=settings.bootstrap_admin_email,
            password=settings.bootstrap_admin_password,
            tenant_id=settings.bootstrap_admin_tenant_id,
        )

    yield

    app.state.resume_executor.shutdown(wait=False)
    app.state.neo4j.close()

app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
app.include_router(resume_router)
