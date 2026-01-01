import json
import os
import tempfile
import uuid

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List

import fitz
import pytz
import tiktoken

from fastapi import UploadFile

from app.config.settings import get_settings
from app.db.neo4j_client import Neo4jClient
from app.prompts.resume_prompts import resume_extraction_prompt
# from app.utils.contact_validation import validate_contact_info
IST = pytz.timezone("Asia/Kolkata")
STORAGE_DIR = "storage"
LOG_FILE = os.path.join(STORAGE_DIR, "resume_processing.log")
DEFAULT_TENANT_ID = "hr_org_1"

os.makedirs(STORAGE_DIR, exist_ok=True)


settings = get_settings()
ENCODER = tiktoken.get_encoding("cl100k_base")  # ~DeepSeek compatible

def count_tokens(text: str) -> int:
    return len(ENCODER.encode(text))

def _ist_now_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def log_info(msg: str) -> None:
    ts = _ist_now_str()
    print(f"{ts} | INFO | {msg.encode('ascii', 'ignore').decode('ascii')}")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{ts} | INFO | {msg}\n")


def log_error(msg: str) -> None:
    ts = _ist_now_str()
    print(f"{ts} | ERROR | {msg.encode('ascii', 'ignore').decode('ascii')}")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"{ts} | ERROR | {msg}\n")


def store_resume_file(file: UploadFile, resume_id: str) -> str:
    resume_dir = os.path.join(STORAGE_DIR, resume_id)
    os.makedirs(resume_dir, exist_ok=True)
    path = os.path.join(resume_dir, file.filename)
    file.file.seek(0)
    with open(path, "wb") as f:
        f.write(file.file.read())
    return path


def store_parsed_json(resume_id: str, parsed: Dict[str, Any]) -> str:
    resume_dir = os.path.join(STORAGE_DIR, resume_id)
    os.makedirs(resume_dir, exist_ok=True)
    path = os.path.join(resume_dir, "parsed.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(parsed, f, indent=2, ensure_ascii=False)
    return path


def extract_text_from_pdf(file: UploadFile) -> str:
    file.file.seek(0)
    with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp:
        tmp.write(file.file.read())
        tmp_path = tmp.name
    try:
        doc = fitz.open(tmp_path)
        text = " ".join(page.get_text() for page in doc)
        doc.close()
        return text.strip()
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)  # Guaranteed cleanup

def read_file_sync(file: UploadFile) -> str:
    if file.filename.lower().endswith(".pdf"):
        return extract_text_from_pdf(file)

    file.file.seek(0)
    return file.file.read().decode("utf-8", errors="ignore").strip()


def safe_graph_data(
    resume_id: str,
    filename: str,
    parsed: Dict[str, Any],
    tenant_id: str = DEFAULT_TENANT_ID,
) -> Dict[str, Any]:
    cand = parsed.get("candidate", {}) if isinstance(parsed.get("candidate"), dict) else {}

    candidate = {
        "name": cand.get("name") or filename.replace(".pdf", "").title(),
        "email": cand.get("email") or f"{filename.replace('.pdf','')}@fallback.com",
        "phone": cand.get("phone"),
        "github": cand.get("github"),
        "linkedin": cand.get("linkedin"),
        "location": cand.get("location"),
        "summary": cand.get("summary"),
        "current_designation": cand.get("current_designation"),
        "total_yoe": float(cand.get("total_yoe") or 0.0),
    }

    skills = parsed.get("skills", {})
    if not isinstance(skills, dict):
        skills = {}

    skills_by_category: Dict[str, List[str]] = {}
    for k in ["ai", "programming", "tools", "others"]:
        v = skills.get(k, [])
        skills_by_category[k] = [str(x).strip() for x in v] if isinstance(v, list) else []

    return {
        "resume_id": resume_id,
        "tenant_id": tenant_id,
        "created_at_ist": _ist_now_str(),
        "candidate": candidate,
        "skills_by_category": skills_by_category,
        "experiences": parsed.get("experiences", []) or [],
        "standalone_projects": parsed.get("projects", []) or [],
        "education": parsed.get("education", []) or [],
        "certifications": parsed.get("certifications", []) or [],
    }


class ResumeService:
    def __init__(self, neo4j: Neo4jClient, llm, executor: ThreadPoolExecutor):
        self.neo4j = neo4j
        self.llm = llm
        self.executor = executor
    
    def process_single_resume(self, file: UploadFile, tenant_id: str = DEFAULT_TENANT_ID) -> Dict[str, Any]:
        resume_id = str(uuid.uuid4())
        try:
            log_info(f"Processing {file.filename} {resume_id[:8]}")
            resume_path = store_resume_file(file, resume_id)
            text = read_file_sync(file)
            if len(text) < 100:
                raise ValueError("Resume too short")
            token_count = count_tokens(text)
            prompt = resume_extraction_prompt()
            prompt_tokens = count_tokens(prompt)
            total_est = token_count + prompt_tokens + 2000  # Buffer for output/system
            log_info(f"Resume {resume_id[:8]}: text_tokens={token_count}, prompt_tokens={prompt_tokens}, est_total={total_est}")
            if total_est > 100000:  # Warn near limit
                log_error(f"High token resume {resume_id}: {total_est} tokens - consider chunking")
            parsed = self.llm.extract_resume(text)
            json_path = store_parsed_json(resume_id, parsed)
            graph_data = safe_graph_data(resume_id, file.filename, parsed, tenant_id)
            self.neo4j.create_candidate_graph(graph_data)
            return {
                "resume_id": resume_id,
                "tenant_id": tenant_id,
                "email": graph_data["candidate"]["email"],
                "status": "processed",
                "storage_dir": resume_id,
                "resume_file": resume_path,
                "parsed_json": json_path,
            }
        except ValueError as e:
            log_error(f"{file.filename} {resume_id[:8]}: {str(e)}")
        except Exception as e:
            log_error(f"{file.filename} {resume_id[:8]}: Unexpected {type(e).__name__}: {str(e)}")

    def process_multiple_resumes(self, files: List[UploadFile], tenant_id: str = DEFAULT_TENANT_ID) -> List[Dict[str, Any]]:
        futures = [self.executor.submit(self.process_single_resume, f, tenant_id) for f in files]
        results: List[Dict[str, Any]] = []
        for fut in as_completed(futures):
            results.append(fut.result())
        return results
