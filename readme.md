# NeuroHire 🚀🧠  
**AI-powered Resume Processing + Neo4j Talent Graph + HR Tools (ATS-style)**

Built to ingest resumes (PDF), extract structured info using DeepSeek LLM, persist a rich candidate graph in Neo4j, and enable HR workflows like skill filtering, JD matching, and candidate Q&A.  

---

## ✨ Key Highlights
- 🧾 **Resume → Structured JSON** via DeepSeek LLM extraction (robust JSON parsing + validation-ready).  
- 🧩 **Neo4j Graph Modeling**: `Tenant → Resume → Candidate → Skills / Experience / Education / Certifications`.  
- 🔐 **Auth + Sessions**: JWT + Redis-backed sessions (server-side revocation).  
- 🚦 **Login Rate Limiting** (IP-based) to reduce brute-force risk.  
- 📊 **Token usage logging** (tiktoken-based) to control LLM costs and track payload sizes.  
- 🏢 **Multi-tenant ready** using `tenant_id` throughout graph and session context.  

---

## 🏗️ Tech Stack
- ⚡ **FastAPI** (REST APIs)
- 🧠 **DeepSeek API** (LLM extraction + candidate chat)
- 🕸️ **Neo4j** (candidate graph database)
- 🧠 **Redis** (sessions + auth state)
- 🧵 **ThreadPoolExecutor** for concurrent resume processing

---

## 📁 Project Structure
```text
app/
  api/
    routes_resume.py          # Auth, resume processing, JD match, candidate chat
    deps.py                   # Dependency injection
  chat/
    deepseek_chat.py          # Candidate Q&A
    graph_query.py            # Graph fetch for Q&A context
  config/
    settings.py               # Environment-driven settings
  db/
    neo4j_client.py           # Graph writes + user auth in Neo4j
  llm/
    deepseek_client.py        # DeepSeek wrapper + JSON parsing
  security/
    jwt.py                    # JWT encode/decode
    redis_sessions.py         # Redis session store
    auth_deps.py              # HR/Admin guards + session validation
  services/
    resume_service.py         # Resume extraction + store + graph write
    jd_match_service.py       # Candidate scoring for JD match
main.py                       # App bootstrap + lifespan init
```

---

## ⚙️ Setup & Run (Local)
### 1) Create `.env`
Make sure these are configured (names match `Settings`):

```env
APP_NAME=NeuroHire
ENV=dev

# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password

# Redis
REDIS_URL=redis://localhost:6379/0
REDIS_SESSION_PREFIX=hr_sessions:
REDIS_SESSION_TTL_SECONDS=86400

# DeepSeek
DEEPSEEK_API_KEY=your_key
DEEPSEEK_MODEL_NAME=deepseek-chat

# JWT
JWT_SECRET=change_me_now
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_MINUTES=1440

# Concurrency
MAX_CONCURRENT_RESUMES=5

# Bootstrap admin (optional)
BOOTSTRAP_ADMIN_EMAIL=admin@neurohire.com
BOOTSTRAP_ADMIN_PASSWORD=adminpass
BOOTSTRAP_ADMIN_TENANT_ID=hrorg1
```

> Tip: `BOOTSTRAP_ADMIN_*` auto-creates an admin HR user on startup.  

### 2) Install deps
```bash
pip install -r requirements.txt
```

### 3) Start API
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

---

## 🔐 Auth Flow (JWT + Redis Sessions)
### ✅ Login
`POST /resumes/auth/login`  
- Creates a Redis session and returns an access token.

### ✅ Use token
For protected endpoints, add header:
```http
Authorization: Bearer <token>
```

### ✅ Logout
`POST /resumes/auth/logout`  
- Revokes the Redis session (server-side logout).  

---

## 🧾 Resume Processing
### Upload & Process
`POST /resumes/process`  
- Accepts PDF uploads (with size/type validation) and processes via LLM extraction + Neo4j graph write.  
- Uses a thread pool to process multiple resumes concurrently.  

### Filter candidates by skills
`POST /resumes/filter-by-skills`  
- Runs a Neo4j query scoped by tenant.  

---

## 🧠 JD Matching (ATS-style)
`POST /resumes/match-by-jd`  
- Extracts must-have / nice-to-have skills and min YOE from the job description via LLM, then scores candidates.  

---

## 💬 Candidate Chat (Resume Q&A)
`POST /resumes/candidate-chat`  
- Fetches the candidate profile from Neo4j and answers questions using DeepSeek chat constrained to profile context.  

---

## 🧯 Observability & Logs
- Resume processing writes status + errors to `storage/resume_processing.log`.  
- Redis sessions include `tenant` and are TTL-based (auto-expiry).  
- Token counting (tiktoken) can be used to log `text_tokens` per resume to estimate LLM usage.  

---

## 🛡️ Security Notes
- Passwords are hashed using PBKDF2 in Neo4j HR user records.  
- Sessions are stored in Redis and verified per request (revocation supported).  
- Login rate limiting protects against brute force attempts.  

---

## 🧭 Roadmap (Next 🔥 Upgrades)
- 🔁 **LLM key pooling** (multiple API keys, dynamic throttling, per-tenant fairness).
- 📈 Metrics dashboard (latency, token usage, error rates).
- 🧼 Storage cleanup job for old resume files.
- ✅ Strict Pydantic validation on all LLM outputs (fail-safe parsing).
