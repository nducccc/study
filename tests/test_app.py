import tempfile
import unittest
import sqlite3
from io import BytesIO

from docx import Document
from pathlib import Path

import app as bio_app


class BioMasterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = bio_app.DB_PATH
        self.old_instance = bio_app.INSTANCE_DIR
        bio_app.INSTANCE_DIR = Path(self.tmp.name)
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
        self.old_csrf = bio_app.app.config.get('WTF_CSRF_ENABLED', True)
        bio_app.app.config['WTF_CSRF_ENABLED'] = False
        self.client = bio_app.app.test_client()

    def tearDown(self):
        bio_app.DB_PATH = self.old
        bio_app.INSTANCE_DIR = self.old_instance
        bio_app.app.config['WTF_CSRF_ENABLED'] = self.old_csrf
        self.tmp.cleanup()

    def add_question(self):
        bio_app.insert_questions([{
            "prompt": "DNA có mấy mạch?",
            "options": {"A": "Một", "B": "Hai"},
            "answer": "B",
            "explanation": "DNA thường gồm hai mạch."
        }])

    def test_password_gate_and_login(self):
        old_password = bio_app.APP_PASSWORD
        bio_app.APP_PASSWORD = "test-only-password"
        try:
            response = self.client.get("/", follow_redirects=False)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login", response.headers["Location"])
            response = self.client.post("/login", data={"password": "wrong"})
            self.assertEqual(response.status_code, 200)
            response = self.client.post("/login", data={"password": "test-only-password"})
            self.assertEqual(response.status_code, 302)
            response = self.client.get("/")
            self.assertEqual(response.status_code, 200)
            response = self.client.post("/logout")
            self.assertEqual(response.status_code, 302)
            response = self.client.get("/", follow_redirects=False)
            self.assertEqual(response.status_code, 302)
        finally:
            bio_app.APP_PASSWORD = old_password

    def test_health_check(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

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
        response.close()

    def test_restore_rejects_wrong_schema_even_if_tables_exist(self):
        backup_path = Path(self.tmp.name) / "wrong_schema.sqlite3"
        source = sqlite3.connect(backup_path)
        for table in ("questions", "attempts", "review_items", "study_documents", "question_drafts"):
            source.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)")
        source.commit()
        source.close()
        with backup_path.open("rb") as handle:
            response = self.client.post(
                "/restore",
                data={"file": (BytesIO(handle.read()), "wrong_schema.sqlite3")},
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        with bio_app.db() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0], 0)

    def test_backup_is_valid_sqlite_snapshot(self):
        self.add_question()
        response = self.client.get("/backup")
        snapshot = sqlite3.connect(":memory:")
        snapshot.deserialize(response.data)
        self.assertEqual(snapshot.execute("SELECT COUNT(*) FROM questions").fetchone()[0], 1)
        snapshot.close()
        response.close()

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


    def test_upload_docx_extracts_text(self):
        buffer = BytesIO()
        document = Document()
        document.add_paragraph("Quang hợp diễn ra ở lục lạp.")
        document.save(buffer)
        buffer.seek(0)
        response = self.client.post(
            "/documents",
            data={"file": (buffer, "bai_hoc.docx")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with bio_app.db() as conn:
            row = conn.execute(
                "SELECT filename, file_type, extracted_text, char_count FROM study_documents"
            ).fetchone()
        self.assertEqual(row["filename"], "bai_hoc.docx")
        self.assertEqual(row["file_type"], "DOCX")
        self.assertIn("Quang hợp diễn ra ở lục lạp.", row["extracted_text"])
        self.assertEqual(row["char_count"], len(row["extracted_text"]))

    def test_upload_rejects_unsupported_document_type(self):
        response = self.client.post(
            "/documents",
            data={"file": (BytesIO(b"not a document"), "notes.txt")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with bio_app.db() as conn:
            count = conn.execute("SELECT COUNT(*) FROM study_documents").fetchone()[0]
        self.assertEqual(count, 0)



    def test_restore_valid_backup_creates_safety_copy(self):
        backup_path = Path(self.tmp.name) / "valid.sqlite3"
        source = sqlite3.connect(backup_path)
        source.executescript("""
            CREATE TABLE questions (id INTEGER PRIMARY KEY, subject TEXT NOT NULL DEFAULT 'Sinh học',
                chapter TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL DEFAULT '',
                difficulty TEXT NOT NULL DEFAULT 'Cơ bản', prompt TEXT NOT NULL,
                options TEXT NOT NULL, answer TEXT NOT NULL, explanation TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE attempts (id INTEGER PRIMARY KEY, title TEXT NOT NULL, total INTEGER NOT NULL,
                correct INTEGER NOT NULL, score REAL NOT NULL, answers_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE review_items (question_id INTEGER PRIMARY KEY, note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE study_documents (id INTEGER PRIMARY KEY, filename TEXT NOT NULL,
                file_type TEXT NOT NULL, extracted_text TEXT NOT NULL, char_count INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE question_drafts (id INTEGER PRIMARY KEY, document_id INTEGER,
                question_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            INSERT INTO questions (prompt, options, answer) VALUES
                ('Câu từ bản sao lưu', '{"A":"Đúng","B":"Sai"}', 'A');
        """)
        source.commit()
        source.close()
        with backup_path.open("rb") as handle:
            response = self.client.post(
                "/restore",
                data={"file": (BytesIO(handle.read()), "valid.sqlite3")},
                content_type="multipart/form-data",
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        with bio_app.db() as conn:
            prompt = conn.execute("SELECT prompt FROM questions").fetchone()[0]
        self.assertEqual(prompt, "Câu từ bản sao lưu")
        safety_copies = list(Path(self.tmp.name).glob("bio_master_before_restore_*.sqlite3"))
        self.assertEqual(len(safety_copies), 1)

    def test_restore_rejects_invalid_sqlite_file(self):
        response = self.client.post(
            "/restore",
            data={"file": (BytesIO(b"not sqlite"), "broken.sqlite3")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(bio_app.db().execute("SELECT COUNT(*) FROM questions").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
