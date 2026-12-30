import tempfile
import unittest
from pathlib import Path

import app as bio_app


class BioMasterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = bio_app.DB_PATH
        bio_app.DB_PATH = Path(self.tmp.name) / "test.db"
        bio_app.init_db()
        with bio_app.db() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS study_documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    extracted_text TEXT NOT NULL,
                    char_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS question_drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER REFERENCES study_documents(id) ON DELETE SET NULL,
                    question_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
            """)
        self.client = bio_app.app.test_client()

    def tearDown(self):
        bio_app.DB_PATH = self.old
        self.tmp.cleanup()

    def add_question(self):
        bio_app.insert_questions([{
            "prompt": "DNA có mấy mạch?",
            "options": {"A": "Một", "B": "Hai"},
            "answer": "B",
            "explanation": "DNA thường gồm hai mạch."
        }])

    def test_home(self):
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_add(self):
        response = self.client.post("/admin/add", data={
            "prompt": "Câu hỏi", "option_A": "Một", "option_B": "Hai", "answer": "A"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)

    def test_submit(self):
        self.add_question()
        with bio_app.db() as conn:
            question_id = conn.execute("SELECT id FROM questions").fetchone()[0]
        response = self.client.post("/quiz/submit", json={"answers": {str(question_id): "B"}})
        self.assertEqual(response.get_json()["score"], 10.0)

    def test_review(self):
        self.add_question()
        with bio_app.db() as conn:
            question_id = conn.execute("SELECT id FROM questions").fetchone()[0]
        self.assertTrue(self.client.post(f"/review/{question_id}").get_json()["saved"])

    def test_invalid_answer(self):
        with self.assertRaises(ValueError):
            bio_app.normalize_question({
                "prompt": "x", "options": {"A": "a", "B": "b"}, "answer": "C"
            })

    def test_drafts_page(self):
        response = self.client.get("/drafts")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Câu hỏi nháp".encode(), response.data)

    def test_database_backup(self):
        response = self.client.get("/backup")
        self.assertEqual(response.status_code, 200)
        self.assertIn("bio_master_backup.sqlite3", response.headers.get("Content-Disposition", ""))
        self.assertGreater(len(response.data), 0)

    def test_approve_draft(self):
        question = bio_app.normalize_question({
            "prompt": "Gen là gì?",
            "options": {"A": "Đơn vị di truyền", "B": "Một loại tế bào"},
            "answer": "A",
            "explanation": "Gen là một đơn vị di truyền."
        })
        import json
        with bio_app.db() as conn:
            cursor = conn.execute(
                "INSERT INTO question_drafts (question_json) VALUES (?)",
                (json.dumps(question, ensure_ascii=False),)
            )
            draft_id = cursor.lastrowid
        response = self.client.post(f"/drafts/{draft_id}/approve", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with bio_app.db() as conn:
            count = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
            status = conn.execute(
                "SELECT status FROM question_drafts WHERE id=?", (draft_id,)
            ).fetchone()[0]
        self.assertEqual(count, 1)
        self.assertEqual(status, "approved")


if __name__ == "__main__":
    unittest.main()
