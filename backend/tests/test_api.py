"""API integration tests use a temporary SQLite file and the real route handlers."""
import os
import tempfile
import unittest
from pathlib import Path
import sys

_tmp = tempfile.TemporaryDirectory(prefix="pathpilot-tests-")
os.environ["PATHPILOT_DB"] = str(Path(_tmp.name) / "test.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittest.mock import patch
import pymupdf
from fastapi.testclient import TestClient
import main
from main import app

class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.counter = 0

    def setUp(self):
        type(self).counter += 1
        email = f"student-{self.counter}@example.test"
        r = self.client.post("/api/register", json={"email":email,"password":"strong-password-123"})
        self.assertEqual(r.status_code, 200, r.text)
        self.token = r.json()["token"]
        self.headers = {"Authorization":f"Bearer {self.token}"}
        self.email = email

    def test_register_login_and_persist_profile(self):
        payload = {"name":"Riya", "education":"Undergraduate", "goal":"data-analyst", "skills":["Python","SQL"], "interests":["research"]}
        self.assertEqual(self.client.put("/api/profile", json=payload, headers=self.headers).status_code, 200)
        login = self.client.post("/api/login", json={"email":self.email,"password":"strong-password-123"})
        self.assertEqual(login.status_code, 200)
        reloaded = self.client.get("/api/me", headers={"Authorization":"Bearer "+login.json()["token"]})
        self.assertEqual(reloaded.status_code, 200)
        self.assertEqual(reloaded.json()["skills"], ["Python","SQL"])
        self.assertEqual(reloaded.json()["name"], "Riya")
        updated_profile = {"name":"Riya Updated", "education":"Undergraduate", "goal":"ml-engineer", "skills":["Python","Git"], "interests":["technology"]}
        self.assertEqual(self.client.put("/api/profile", json=updated_profile, headers={"Authorization":"Bearer "+login.json()["token"]}).status_code, 200)
        updated = self.client.get("/api/me", headers={"Authorization":"Bearer "+login.json()["token"]})
        self.assertEqual(updated.json()["name"], "Riya Updated")
        self.assertEqual(updated.json()["skills"], ["Git","Python"])
        self.assertEqual(self.client.post("/api/logout", headers={"Authorization":"Bearer "+login.json()["token"]}).json(), {"logged_out":True})
        self.assertEqual(self.client.get("/api/me", headers={"Authorization":"Bearer "+login.json()["token"]}).status_code, 401)
        relogin = self.client.post("/api/login", json={"email":self.email,"password":"strong-password-123"})
        self.assertEqual(relogin.status_code, 200)
        self.assertEqual(self.client.get("/api/me", headers={"Authorization":"Bearer "+relogin.json()["token"]}).json()["name"], "Riya Updated")
        self.assertEqual(self.client.post("/api/register", json={"email":self.email,"password":"strong-password-123"}).status_code, 409)

    def test_short_password_returns_structured_validation_error(self):
        response = self.client.post("/api/register", json={"email":"short-password@example.test","password":"short1"})
        self.assertEqual(response.status_code, 422)
        issue = response.json()["detail"][0]
        self.assertEqual(issue["loc"], ["body", "password"])
        self.assertEqual(issue["msg"], "String should have at least 8 characters")

    def test_recommendations_change_with_two_profiles(self):
        paths = self.client.get("/api/careers").json()
        self.assertGreaterEqual(len(paths), 2)
        data_profile = {"skills":["Python","SQL","Statistics"],"interests":["research"]}
        self.client.put("/api/profile", json=data_profile, headers=self.headers)
        all_data = self.client.get("/api/recommendations", headers=self.headers).json()
        self.assertEqual(len(all_data), len(paths))
        first = all_data[0]["id"]
        self.assertEqual(first, "data-analyst")
        second_email = f"second-{self.counter}@example.test"
        second = self.client.post("/api/register", json={"email":second_email,"password":"strong-password-123"}).json()
        second_headers = {"Authorization":"Bearer "+second["token"]}
        self.client.put("/api/profile", json={"skills":["HTML","CSS","JavaScript","React","Git"],"interests":["design"]}, headers=second_headers)
        next_path = self.client.get("/api/recommendations", headers=second_headers).json()[0]["id"]
        self.assertEqual(next_path, "frontend-developer")
        self.assertNotEqual(first, next_path)

    def test_roadmap_gap_and_progress_persist(self):
        self.client.put("/api/profile", json={"skills":["Python"]}, headers=self.headers)
        dashboard = self.client.get("/api/dashboard", headers=self.headers).json()
        data = next(c for c in dashboard["recommendations"] if c["id"] == "data-analyst")
        self.assertIn("SQL", data["missing"])
        roadmap = self.client.get("/api/roadmap/data-analyst", headers=self.headers).json()
        self.assertEqual(len(roadmap["milestones"]), 7)
        self.assertEqual({m["stage"] for m in roadmap["milestones"]}, {"Explore","Build foundations","Practice","Showcase"})
        item = roadmap["milestones"][0]
        self.assertTrue(self.client.patch(f"/api/milestones/{item['id']}", headers=self.headers).json()["done"])
        again = self.client.get("/api/roadmap/data-analyst", headers=self.headers).json()
        self.assertTrue(next(m for m in again["milestones"] if m["id"] == item["id"])["done"])

    def test_resume_valid_invalid_and_size_limit(self):
        doc = pymupdf.open()
        doc.new_page().insert_text((72,72), "Python SQL Statistics Excel Data visualization")
        valid = doc.tobytes()
        response = self.client.post("/api/resume", headers=self.headers, files={"file":("resume.pdf",valid,"application/pdf")})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("SQL", response.json()["skills"])
        bad_type = self.client.post("/api/resume", headers=self.headers, files={"file":("resume.txt",b"hello","text/plain")})
        self.assertEqual(bad_type.status_code, 415)
        malformed = self.client.post("/api/resume", headers=self.headers, files={"file":("broken.pdf",b"not a pdf","application/pdf")})
        self.assertEqual(malformed.status_code, 422)
        oversized = self.client.post("/api/resume", headers=self.headers, files={"file":("large.pdf",b"0"*5_000_001,"application/pdf")})
        self.assertEqual(oversized.status_code, 413)

    def test_interview_and_auth_protection(self):
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        question = "How would you handle missing values?"
        result = self.client.post("/api/interview", headers=self.headers, json={"career_id":"data-analyst","question":question,"answer":"I would inspect the pattern because missingness can carry meaning. For example, I would compare rates and document the choice."})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertIn("feedback", result.json())
        invalid = self.client.post("/api/interview", headers=self.headers, json={"career_id":"data-analyst","question":"unlisted prompt","answer":"This is a sufficiently long response."})
        self.assertEqual(invalid.status_code, 422)


class PostgresCompatibilityTests(unittest.TestCase):
    def test_database_url_normalization(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://user:pass@ep-demo.neon.tech/neondb"}):
            self.assertEqual(main._database_url(), "postgresql://user:pass@ep-demo.neon.tech/neondb")

    def test_postgres_placeholder_conversion_and_ddl(self):
        executed = []

        class FakeCursor:
            def fetchone(self):
                return {"id": 42}

        class FakeRawConn:
            def execute(self, sql, params=()):
                executed.append((sql, params))
                return FakeCursor()

            def commit(self):
                pass

            def rollback(self):
                pass

            def close(self):
                pass

        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://user:pass@ep-demo.neon.tech/neondb"}):
            with patch.object(main.psycopg, "connect", return_value=FakeRawConn()) as mock_connect:
                main.init()
                mock_connect.assert_called_once()
                _, kwargs = mock_connect.call_args
                self.assertEqual(kwargs.get("sslmode"), "require")

        ddl_sql = [sql for sql, _ in executed if sql.startswith("CREATE TABLE")]
        self.assertEqual(len(ddl_sql), 10)
        self.assertTrue(any("SERIAL PRIMARY KEY" in sql for sql in ddl_sql))
        self.assertTrue(any("TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP" in sql for sql in ddl_sql))
        self.assertTrue(all("?" not in sql for sql, _ in executed))
        self.assertTrue(any("%s" in sql and "ON CONFLICT" in sql for sql, _ in executed))

        # Verify IntegrityError tuple covers psycopg when installed.
        self.assertIn(main.psycopg.IntegrityError, main.INTEGRITY_ERRORS)


if __name__ == "__main__":
    unittest.main()
