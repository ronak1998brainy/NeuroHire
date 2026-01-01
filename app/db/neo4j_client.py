from __future__ import annotations

from typing import Any, Dict, List, Optional

import hashlib
import secrets
from datetime import datetime, timezone

from neo4j import GraphDatabase, Driver

from app.config.settings import get_settings

DEFAULT_TENANT_ID = "hr_org_1"


class Neo4jClient:
    """
    Unified Neo4j client.

    - If driver is provided, we reuse it and do NOT close it in .close().
    - If driver is not provided, we create our own and DO close it in .close().
    """

    def __init__(self, driver: Optional[Driver] = None):
        self._owns_driver = driver is None

        if driver is not None:
            self._driver = driver
            return

        settings = get_settings()
        self._driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
        )

    @property
    def driver(self) -> Driver:
        # compatibility for code that expects .driver
        return self._driver

    def close(self) -> None:
        if self._owns_driver and self._driver is not None:
            self._driver.close()

    # ============================================================
    # Resume Graph Write
    # ============================================================

    def create_candidate_graph(self, data: Dict[str, Any]) -> None:
        with self._driver.session() as session:
            session.execute_write(self._create_graph_tx, data)

    @staticmethod
    def _create_graph_tx(tx, data: Dict[str, Any]) -> None:
        tenant_id: str = data.get("tenant_id", DEFAULT_TENANT_ID)
        resume_id: str = data["resume_id"]
        created_at_ist: str = data.get("created_at_ist")

        candidate: Dict[str, Any] = data["candidate"]
        email: str = candidate["email"]
        name: str = candidate.get("name") or "Unknown"

        skills_by_category: Dict[str, List[str]] = data.get("skills_by_category", {})
        experiences: List[Dict[str, Any]] = data.get("experiences", [])
        standalone_projects: List[Dict[str, Any]] = data.get("standalone_projects", [])
        education: List[Dict[str, Any]] = data.get("education", [])
        certifications: List[Dict[str, Any]] = data.get("certifications", [])

        tx.run(
            """
            MERGE (t:Tenant {id: $tenant_id})
            MERGE (r:Resume {id: $resume_id, tenant_id: $tenant_id})
            SET r.created_at_ist = coalesce($created_at_ist, r.created_at_ist)
            MERGE (c:Candidate {email: $email, tenant_id: $tenant_id})
            SET c.name = $name
            MERGE (t)-[:HAS_RESUME]->(r)
            MERGE (c)-[:SUBMITTED_RESUME]->(r)
            """,
            tenant_id=tenant_id,
            resume_id=resume_id,
            created_at_ist=created_at_ist,
            email=email,
            name=name,
        )

        def _upsert_value(rel_type: str, label: str, value: Any) -> None:
            if value is None or str(value).strip() == "":
                return
            tx.run(
                f"""
                MATCH (c:Candidate {{email: $email, tenant_id: $tenant_id}})
                MERGE (n:{label} {{resume_id: $resume_id, tenant_id: $tenant_id, candidate_email: $email}})
                SET n.value = $value
                MERGE (c)-[:{rel_type}]->(n)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                value=str(value).strip(),
            )

        _upsert_value("HAS_PHONE", "Phone", candidate.get("phone"))
        _upsert_value("HAS_LOCATION", "Location", candidate.get("location"))
        _upsert_value("HAS_GITHUB", "Github", candidate.get("github"))
        _upsert_value("HAS_LINKEDIN", "LinkedIn", candidate.get("linkedin"))

        if candidate.get("summary"):
            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (s:Summary {resume_id: $resume_id, tenant_id: $tenant_id, candidate_email: $email})
                SET s.text = $text
                MERGE (c)-[:HAS_SUMMARY]->(s)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                text=candidate.get("summary"),
            )

        if candidate.get("current_designation"):
            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (d:Designation {resume_id: $resume_id, tenant_id: $tenant_id, candidate_email: $email})
                SET d.title = $title
                MERGE (c)-[:HAS_CURRENT_DESIGNATION]->(d)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                title=candidate.get("current_designation"),
            )

        tx.run(
            """
            MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
            MERGE (y:YOE {resume_id: $resume_id, tenant_id: $tenant_id, candidate_email: $email})
            SET y.years = $years
            MERGE (c)-[:HAS_YOE]->(y)
            """,
            email=email,
            tenant_id=tenant_id,
            resume_id=resume_id,
            years=float(candidate.get("total_yoe") or 0.0),
        )

        # Skills
        for cat_key, skills in (skills_by_category or {}).items():
            cat_uid = f"{resume_id}:skillcat:{cat_key}"
            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (cat:SkillCategory {uid: $uid})
                SET cat.category_key = $category_key,
                    cat.name = $name,
                    cat.resume_id = $resume_id,
                    cat.tenant_id = $tenant_id,
                    cat.candidate_email = $email
                MERGE (c)-[:HAS_SKILL_CATEGORY]->(cat)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                uid=cat_uid,
                category_key=cat_key,
                name=str(cat_key).upper(),
            )

            for s in skills or []:
                s_name = str(s).strip()
                if not s_name:
                    continue
                skill_uid = f"{resume_id}:skill:{cat_key}:{s_name.lower()}"
                tx.run(
                    """
                    MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                    MATCH (cat:SkillCategory {uid: $cat_uid})
                    MERGE (sk:Skill {uid: $uid})
                    SET sk.name = $skill_name,
                        sk.resume_id = $resume_id,
                        sk.tenant_id = $tenant_id,
                        sk.candidate_email = $email
                    MERGE (cat)-[:HAS_SKILL]->(sk)
                    MERGE (c)-[:HAS_SKILL]->(sk)
                    """,
                    email=email,
                    tenant_id=tenant_id,
                    resume_id=resume_id,
                    cat_uid=cat_uid,
                    uid=skill_uid,
                    skill_name=s_name,
                )

        # Experiences / projects / education / certs
        # (Keeping your existing logic structure; assumes keys like company_name, start_date, etc.)
        for i, exp in enumerate(experiences or []):
            exp_uid = f"{resume_id}:exp:{i}:{exp.get('kind','experience')}"
            company_name = exp.get("company_name") or "Unknown"
            role = exp.get("role") or "Unknown"
            kind = exp.get("kind") or "experience"

            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (e:Experience {uid: $uid})
                SET e.kind = $kind,
                    e.company_name = $company_name,
                    e.role = $role,
                    e.resume_id = $resume_id,
                    e.tenant_id = $tenant_id,
                    e.candidate_email = $email
                MERGE (c)-[:HAS_EXPERIENCE]->(e)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                uid=exp_uid,
                kind=kind,
                company_name=company_name,
                role=role,
            )

            sd = exp.get("start_date")
            ed = exp.get("end_date")
            if (sd and str(sd).strip()) or (ed and str(ed).strip()):
                d_uid = f"{exp_uid}:date"
                tx.run(
                    """
                    MATCH (e:Experience {uid: $exp_uid})
                    MERGE (d:ExperienceDate {uid: $d_uid})
                    SET d.start_date = $start_date,
                        d.end_date = $end_date,
                        d.resume_id = $resume_id,
                        d.tenant_id = $tenant_id,
                        d.candidate_email = $email
                    MERGE (e)-[:HAS_DATE]->(d)
                    """,
                    exp_uid=exp_uid,
                    d_uid=d_uid,
                    start_date=sd,
                    end_date=ed,
                    resume_id=resume_id,
                    tenant_id=tenant_id,
                    email=email,
                )

            co_uid = f"{exp_uid}:company:{company_name.lower()}"
            tx.run(
                """
                MATCH (e:Experience {uid: $exp_uid})
                MERGE (co:Company {uid: $co_uid})
                SET co.name = $company_name,
                    co.resume_id = $resume_id,
                    co.tenant_id = $tenant_id,
                    co.candidate_email = $email
                MERGE (e)-[:AT_COMPANY]->(co)
                """,
                exp_uid=exp_uid,
                co_uid=co_uid,
                company_name=company_name,
                resume_id=resume_id,
                tenant_id=tenant_id,
                email=email,
            )

        # Education
        for i, edu in enumerate(education or []):
            edu_uid = f"{resume_id}:edu:{i}"
            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (e:Education {uid: $uid})
                SET e.degree = $degree,
                    e.field = $field,
                    e.institute = $institute,
                    e.resume_id = $resume_id,
                    e.tenant_id = $tenant_id,
                    e.candidate_email = $email
                MERGE (c)-[:HAS_EDUCATION]->(e)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                uid=edu_uid,
                degree=edu.get("degree"),
                field=edu.get("field"),
                institute=edu.get("institute"),
            )

        # Certifications
        for i, cert in enumerate(certifications or []):
            cert_uid = f"{resume_id}:cert:{i}"
            tx.run(
                """
                MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
                MERGE (x:Certification {uid: $uid})
                SET x.name = $name,
                    x.issuer = $issuer,
                    x.resume_id = $resume_id,
                    x.tenant_id = $tenant_id,
                    x.candidate_email = $email
                MERGE (c)-[:HAS_CERTIFICATION]->(x)
                """,
                email=email,
                tenant_id=tenant_id,
                resume_id=resume_id,
                uid=cert_uid,
                name=cert.get("name"),
                issuer=cert.get("issuer"),
            )

    # ============================================================
    # Tenant-aware Query
    # ============================================================

    def query_resumes_by_skills(self, skills: List[str], tenant_id: str) -> List[Dict[str, Any]]:
        skills = [str(s).strip() for s in (skills or []) if str(s).strip()]
        if not skills:
            return []

        with self._driver.session() as session:
            return session.execute_read(self._query_resumes_by_skills_tx, skills, tenant_id)

    @staticmethod
    def _query_resumes_by_skills_tx(tx, skills: List[str], tenant_id: str) -> List[Dict[str, Any]]:
        rows = tx.run(
            """
            MATCH (c:Candidate {tenant_id: $tenant_id})-[:SUBMITTED_RESUME]->(r:Resume {tenant_id: $tenant_id})
            OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill {tenant_id: $tenant_id})
            WITH c, r, collect(DISTINCT s.name) AS all_skills
            WITH c, r, [x IN all_skills WHERE toLower(x) IN $skills_lc] AS matched
            WHERE size(matched) > 0
            RETURN c.email AS email,
                   c.name AS name,
                   r.id AS resume_id,
                   matched AS matched_skills
            ORDER BY size(matched) DESC, c.email ASC
            """,
            tenant_id=tenant_id,
            skills_lc=[s.lower() for s in skills],
        )
        return [dict(r) for r in rows]

    # ============================================================
    # Auth: HRUser (Neo4j) + Bootstrap admin
    # ============================================================

    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _utc_ts(dt: datetime) -> int:
        return int(dt.timestamp())

    @staticmethod
    def _hash_password(password: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
        salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)
        return dk.hex(), salt.hex()

    def ensure_bootstrap_admin(self, email: str, password: str, tenant_id: str) -> None:
        pwd_hash, salt_hex = self._hash_password(password)
        now_ts = self._utc_ts(self._utc_now())

        with self._driver.session() as session:
            session.execute_write(self._ensure_admin_tx, email, pwd_hash, salt_hex, tenant_id, now_ts)

    @staticmethod
    def _ensure_admin_tx(tx, email: str, pwd_hash: str, salt_hex: str, tenant_id: str, now_ts: int) -> None:
        tx.run(
            """
            MERGE (u:HRUser {email: $email})
            ON CREATE SET
                u.user_id = randomUUID(),
                u.role = 'admin',
                u.tenant_id = $tenant_id,
                u.password_hash = $password_hash,
                u.password_salt = $password_salt,
                u.is_active = true,
                u.created_at_ts = $created_at_ts
            """,
            email=email,
            tenant_id=tenant_id,
            password_hash=pwd_hash,
            password_salt=salt_hex,
            created_at_ts=now_ts,
        )

    def create_hr_user(self, email: str, password: str, tenant_id: str, role: str = "hr") -> Dict[str, Any]:
        pwd_hash, salt_hex = self._hash_password(password)
        now_ts = self._utc_ts(self._utc_now())

        with self._driver.session() as session:
            return session.execute_write(self._create_hr_user_tx, email, pwd_hash, salt_hex, tenant_id, role, now_ts)

    @staticmethod
    def _create_hr_user_tx(tx, email: str, pwd_hash: str, salt_hex: str, tenant_id: str, role: str, now_ts: int) -> Dict[str, Any]:
        rec = tx.run(
            """
            MERGE (u:HRUser {email: $email})
            ON CREATE SET
                u.user_id = randomUUID(),
                u.created_at_ts = $created_at_ts
            SET
                u.role = $role,
                u.tenant_id = $tenant_id,
                u.password_hash = $password_hash,
                u.password_salt = $password_salt,
                u.is_active = true
            RETURN u.user_id AS user_id, u.email AS email, u.role AS role, u.tenant_id AS tenant_id, u.is_active AS is_active
            """,
            email=email,
            role=role,
            tenant_id=tenant_id,
            password_hash=pwd_hash,
            password_salt=salt_hex,
            created_at_ts=now_ts,
        ).single()
        return dict(rec) if rec else {}

    def authenticate_user(self, email: str, password: str) -> Optional[Dict[str, Any]]:
        with self._driver.session() as session:
            user = session.execute_read(self._get_user_by_email_tx, email)

        if not user or not user.get("is_active"):
            return None

        expected_hash = user.get("password_hash")
        salt_hex = user.get("password_salt")
        got_hash, _ = self._hash_password(password, salt_hex=salt_hex)

        if got_hash != expected_hash:
            return None

        return {
            "user_id": user["user_id"],
            "email": user["email"],
            "role": user["role"],
            "tenant_id": user["tenant_id"],
            "is_active": user["is_active"],
        }

    @staticmethod
    def _get_user_by_email_tx(tx, email: str) -> Optional[Dict[str, Any]]:
        rec = tx.run(
            """
            MATCH (u:HRUser {email: $email})
            RETURN u.user_id AS user_id,
                   u.email AS email,
                   u.role AS role,
                   u.tenant_id AS tenant_id,
                   u.password_hash AS password_hash,
                   u.password_salt AS password_salt,
                   u.is_active AS is_active
            """,
            email=email,
        ).single()
        return dict(rec) if rec else None

    # ============================================================
    # JD match candidates fetch
    # ============================================================

    def fetch_candidates_for_jd_match(self, tenant_id: str) -> List[Dict[str, Any]]:
        with self._driver.session() as session:
            return session.execute_read(self._fetch_candidates_for_jd_match_tx, tenant_id)

    @staticmethod
    def _fetch_candidates_for_jd_match_tx(tx, tenant_id: str) -> List[Dict[str, Any]]:
        rows = tx.run(
            """
            MATCH (c:Candidate {tenant_id: $tenant_id})-[:SUBMITTED_RESUME]->(r:Resume {tenant_id: $tenant_id})
            OPTIONAL MATCH (c)-[:HAS_YOE]->(y:YOE {tenant_id: $tenant_id})
            OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill {tenant_id: $tenant_id})
            WITH c, r, coalesce(y.years, 0.0) AS total_yoe, collect(DISTINCT toLower(s.name)) AS skills
            RETURN c.email AS email,
                   c.name AS name,
                   r.id AS resume_id,
                   total_yoe AS total_yoe,
                   skills AS skills
            """,
            tenant_id=tenant_id,
        )
        return [dict(r) for r in rows]
