from typing import Dict, Any, List

from neo4j import Driver

DEFAULT_TENANT_ID = "hr_org_1"


class ChatGraphService:
    def __init__(self, driver: Driver, tenant_id: str = DEFAULT_TENANT_ID) -> None:
        self._driver = driver
        self.tenant_id = tenant_id

    def close(self) -> None:
        # Driver lifecycle is managed by FastAPI lifespan (main.py).
        # This method is kept only for backward compatibility.
        return

    def get_candidate_profile(self, email: str) -> Dict[str, Any]:
        with self._driver.session() as session:
            basic = session.execute_read(self._basic_tx, email, self.tenant_id)
            skills = session.execute_read(self._skills_tx, email, self.tenant_id)
            exp = session.execute_read(self._experience_tx, email, self.tenant_id)
            edu = session.execute_read(self._education_tx, email, self.tenant_id)
            certs = session.execute_read(self._cert_tx, email, self.tenant_id)

        return {
            "candidate": basic or {},
            "skills_by_category": skills or {},
            "experiences": exp or [],
            "education": edu or [],
            "certifications": certs or [],
        }

    def list_candidates_with_skills(self) -> List[Dict[str, Any]]:
        with self._driver.session() as session:
            return session.execute_read(self._list_candidates_with_skills_tx, self.tenant_id)

    @staticmethod
    def _basic_tx(tx, email: str, tenant_id: str) -> Dict[str, Any]:
        q = """
        MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
        OPTIONAL MATCH (c)-[:HAS_YOE]->(y:YOE)
        OPTIONAL MATCH (c)-[:HAS_CURRENT_DESIGNATION]->(d:Designation)
        OPTIONAL MATCH (c)-[:HAS_LOCATION]->(loc:Location)
        OPTIONAL MATCH (c)-[:HAS_GITHUB]->(g:Github)
        OPTIONAL MATCH (c)-[:HAS_LINKEDIN]->(l:LinkedIn)
        RETURN c.name AS name,
               c.email AS email,
               y.years AS total_yoe,
               d.title AS current_designation,
               loc.value AS location,
               g.value AS github_url,
               l.value AS linkedin_url
        """
        rec = tx.run(q, email=email, tenant_id=tenant_id).single()
        return dict(rec) if rec else {}

    @staticmethod
    def _skills_tx(tx, email: str, tenant_id: str) -> Dict[str, List[str]]:
        q = """
        MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})
              -[:HAS_SKILL_CATEGORY]->(cat:SkillCategory)
              -[:HAS_SKILL]->(s:Skill)
        WHERE s.candidate_email = $email AND s.tenant_id = $tenant_id
        RETURN cat.name AS category, collect(DISTINCT s.name) AS skills
        """
        rows = tx.run(q, email=email, tenant_id=tenant_id)
        out: Dict[str, List[str]] = {}
        for row in rows:
            out[row["category"]] = row["skills"]
        return out

    @staticmethod
    def _experience_tx(tx, email: str, tenant_id: str) -> List[Dict[str, Any]]:
        q = """
        MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})-[:WORKED_AT]->(co:Company {tenant_id: $tenant_id})
        OPTIONAL MATCH (co)-[:HAS_DURATION]->(d:Duration)
        OPTIONAL MATCH (co)-[:HAS_PROJECT]->(p:Project)
        RETURN co.name AS company,
               co.role AS role,
               d.start_year AS start_year,
               d.end_year AS end_year,
               collect(DISTINCT {project_name: p.name, description: p.description}) AS projects
        """
        rows = tx.run(q, email=email, tenant_id=tenant_id)
        return [dict(r) for r in rows]

    @staticmethod
    def _education_tx(tx, email: str, tenant_id: str) -> List[Dict[str, Any]]:
        q = """
        MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})-[:HAS_EDUCATION]->(e:Education)
        RETURN e.degree AS degree,
               e.field AS field,
               e.institute AS institute,
               e.start_year AS start_year,
               e.end_year AS end_year
        """
        rows = tx.run(q, email=email, tenant_id=tenant_id)
        return [dict(r) for r in rows]

    @staticmethod
    def _cert_tx(tx, email: str, tenant_id: str) -> List[Dict[str, Any]]:
        q = """
        MATCH (c:Candidate {email: $email, tenant_id: $tenant_id})-[:HAS_CERTIFICATION]->(cert:Certification)
        RETURN cert.name AS name,
               cert.issuer AS issuer,
               cert.year AS year
        """
        rows = tx.run(q, email=email, tenant_id=tenant_id)
        return [dict(r) for r in rows]

    @staticmethod
    def _list_candidates_with_skills_tx(tx, tenant_id: str) -> List[Dict[str, Any]]:
        q = """
        MATCH (c:Candidate {tenant_id: $tenant_id})
        OPTIONAL MATCH (c)-[:HAS_YOE]->(y:YOE)
        OPTIONAL MATCH (c)-[:HAS_CURRENT_DESIGNATION]->(d:Designation)
        OPTIONAL MATCH (c)-[:HAS_SKILL]->(s:Skill)
        WHERE s.tenant_id = $tenant_id AND s.candidate_email = c.email
        RETURN c.email AS email,
               c.name AS name,
               y.years AS total_yoe,
               d.title AS current_designation,
               collect(DISTINCT s.name) AS skills
        """
        rows = tx.run(q, tenant_id=tenant_id)
        return [dict(r) for r in rows]
