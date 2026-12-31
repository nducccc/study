from __future__ import annotations

import csv
import io
import hmac
import secrets
import json
import os
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import Flask, flash, jsonify, redirect, render_template, request, send_file, url_for, session
from flask_wtf.csrf import CSRFProtect

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = Path(os.environ.get("BIO_MASTER_DATA_DIR", str(BASE_DIR / "instance"))).expanduser()
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = INSTANCE_DIR / "bio_master.sqlite3"

app = Flask(__name__)
secret_path = INSTANCE_DIR / "secret.key"
if os.environ.get("BIO_MASTER_SECRET"):
    secret_key = os.environ["BIO_MASTER_SECRET"]
elif secret_path.exists():
    secret_key = secret_path.read_text(encoding="utf-8").strip()
else:
    secret_key = secrets.token_hex(32)
    secret_path.write_text(secret_key, encoding="utf-8")
    try:
        secret_path.chmod(0o600)
    except OSError:
        pass
app.config.update(
    SECRET_KEY=secret_key,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("BIO_MASTER_HTTPS", "").lower() == "true",
    PERMANENT_SESSION_LIFETIME=__import__("datetime").timedelta(hours=12),
)
APP_PASSWORD = os.environ.get("BIO_MASTER_PASSWORD", "")
if os.environ.get("BIO_MASTER_ENV", "").lower() == "production":
    if not APP_PASSWORD:
        raise RuntimeError("BIO_MASTER_PASSWORD must be set in production.")
    if not os.environ.get("BIO_MASTER_SECRET"):
        raise RuntimeError("BIO_MASTER_SECRET must be set in production.")
    app.config["SESSION_COOKIE_SECURE"] = True
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
csrf = CSRFProtect(app)


@app.before_request
def require_login():
    if not APP_PASSWORD:
        return None
    if request.endpoint in {"login", "static"}:
        return None
    if not session.get("authenticated"):
        return redirect(url_for("login", next=request.path))
    return None


@app.route("/login", methods=["GET", "POST"])
def login():
    if not APP_PASSWORD:
        return redirect(url_for("index"))
    if request.method == "POST":
        supplied = request.form.get("password", "")
        if hmac.compare_digest(supplied, APP_PASSWORD):
            session.clear()
            session["authenticated"] = True
            session.permanent = True
            destination = request.args.get("next", "")
            if not destination.startswith("/") or destination.startswith("//"):
                destination = url_for("index")
            return redirect(destination)
        flash("Mật khẩu không chính xác.", "error")
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.context_processor
def inject_auth_state():
    return {"auth_enabled": bool(APP_PASSWORD)}


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL DEFAULT 'Sinh học',
            chapter TEXT NOT NULL DEFAULT '',
            topic TEXT NOT NULL DEFAULT '',
            difficulty TEXT NOT NULL DEFAULT 'Cơ bản',
            prompt TEXT NOT NULL,
            options TEXT NOT NULL,
            answer TEXT NOT NULL,
            explanation TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            total INTEGER NOT NULL,
            correct INTEGER NOT NULL,
            score REAL NOT NULL,
            answers_json TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS review_items (
            question_id INTEGER PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)


def question_from_row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["options"] = json.loads(item["options"])
    return item


def normalize_question(raw: dict[str, Any]) -> dict[str, Any]:
    prompt = str(raw.get("prompt", raw.get("question", ""))).strip()
    options = raw.get("options", {})
    if isinstance(options, list):
        options = {chr(65 + i): str(value) for i, value in enumerate(options)}
    if not isinstance(options, dict):
        raise ValueError("options phải là object hoặc danh sách.")
    options = {str(k).upper(): str(v).strip() for k, v in options.items() if str(v).strip()}
    answer = str(raw.get("answer", raw.get("correct_answer", ""))).strip().upper()
    if not prompt:
        raise ValueError("Câu hỏi không được để trống.")
    if len(options) < 2:
        raise ValueError("Mỗi câu hỏi cần ít nhất hai phương án.")
    if answer not in options:
        raise ValueError("Đáp án phải trùng với một khóa phương án.")
    return {
        "subject": str(raw.get("subject", "Sinh học")).strip() or "Sinh học",
        "chapter": str(raw.get("chapter", "")).strip(),
        "topic": str(raw.get("topic", "")).strip(),
        "difficulty": str(raw.get("difficulty", "Cơ bản")).strip() or "Cơ bản",
        "prompt": prompt,
        "options": options,
        "answer": answer,
        "explanation": str(raw.get("explanation", raw.get("solution", ""))).strip(),
    }


def insert_questions(items: list[dict[str, Any]]) -> int:
    prepared = [normalize_question(item) for item in items]
    with db() as conn:
        for q in prepared:
            conn.execute(
                """INSERT INTO questions
                (subject, chapter, topic, difficulty, prompt, options, answer, explanation)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (q["subject"], q["chapter"], q["topic"], q["difficulty"],
                 q["prompt"], json.dumps(q["options"], ensure_ascii=False),
                 q["answer"], q["explanation"]),
            )
    return len(prepared)


@app.get("/healthz")
def healthz():
    try:
        with db() as conn:
            conn.execute("SELECT 1")
        return jsonify({"status": "ok"}), 200
    except sqlite3.Error:
        app.logger.exception("Database health check failed")
        return jsonify({"status": "error"}), 503


@app.get("/")
def index():
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        attempts = conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
        average = conn.execute("SELECT AVG(score) FROM attempts").fetchone()[0]
        recent = conn.execute("SELECT * FROM attempts ORDER BY id DESC LIMIT 5").fetchall()
    return render_template("index.html", total=total, attempts=attempts,
                           average=round(average or 0, 1), recent=recent)


@app.get("/practice")
def practice():
    with db() as conn:
        chapters = [r[0] for r in conn.execute(
            "SELECT DISTINCT chapter FROM questions WHERE chapter <> '' ORDER BY chapter").fetchall()]
        topics = [r[0] for r in conn.execute(
            "SELECT DISTINCT topic FROM questions WHERE topic <> '' ORDER BY topic").fetchall()]
    return render_template("practice.html", chapters=chapters, topics=topics)


@app.post("/quiz/start")
def quiz_start():
    chapter = request.form.get("chapter", "").strip()
    topic = request.form.get("topic", "").strip()
    try:
        amount = max(1, min(100, int(request.form.get("amount", 10))))
    except ValueError:
        amount = 10
    clauses, params = [], []
    if chapter:
        clauses.append("chapter = ?")
        params.append(chapter)
    if topic:
        clauses.append("topic = ?")
        params.append(topic)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with db() as conn:
        rows = conn.execute(
            f"SELECT * FROM questions{where} ORDER BY RANDOM() LIMIT ?", (*params, amount)
        ).fetchall()
    if not rows:
        flash("Chưa có câu hỏi phù hợp. Hãy thêm hoặc nhập dữ liệu trước.", "warning")
        return redirect(url_for("admin"))
    return render_template("quiz.html", questions=[question_from_row(r) for r in rows],
                           title="Bài luyện tập")


@app.post("/quiz/submit")
def quiz_submit():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("answers"), dict):
        return jsonify({"error": "Dữ liệu bài làm không hợp lệ."}), 400
    try:
        ids = [int(k) for k in payload["answers"]]
    except (TypeError, ValueError):
        return jsonify({"error": "Mã câu hỏi không hợp lệ."}), 400
    if not ids:
        return jsonify({"error": "Bài làm chưa có câu trả lời."}), 400
    placeholders = ",".join("?" for _ in ids)
    with db() as conn:
        rows = conn.execute(f"SELECT * FROM questions WHERE id IN ({placeholders})", ids).fetchall()
        by_id = {str(r["id"]): question_from_row(r) for r in rows}
        results, correct = [], 0
        for qid, selected in payload["answers"].items():
            question = by_id.get(str(qid))
            if not question:
                continue
            selected = str(selected).upper()
            is_correct = selected == question["answer"]
            correct += int(is_correct)
            results.append({
                "id": question["id"], "prompt": question["prompt"],
                "selected": selected, "answer": question["answer"],
                "is_correct": is_correct, "explanation": question["explanation"],
            })
        total = len(results)
        if total == 0:
            return jsonify({"error": "Không tìm thấy câu hỏi hợp lệ."}), 400
        score = round(correct / total * 10, 2)
        title = str(payload.get("title", "Bài luyện tập"))[:120]
        conn.execute(
            "INSERT INTO attempts (title, total, correct, score, answers_json) VALUES (?, ?, ?, ?, ?)",
            (title, total, correct, score, json.dumps(results, ensure_ascii=False)),
        )
    return jsonify({"total": total, "correct": correct, "score": score, "results": results})


@app.get("/history")
def history():
    with db() as conn:
        rows = conn.execute("SELECT * FROM attempts ORDER BY id DESC LIMIT 100").fetchall()
    return render_template("history.html", attempts=rows)


@app.get("/review")
def review():
    with db() as conn:
        rows = conn.execute("""
            SELECT q.*, COALESCE(r.note, '') AS note
            FROM review_items r JOIN questions q ON q.id = r.question_id
            ORDER BY r.created_at DESC
        """).fetchall()
    return render_template("review.html", questions=[question_from_row(r) for r in rows])


@app.post("/review/<int:question_id>")
def toggle_review(question_id: int):
    with db() as conn:
        exists = conn.execute("SELECT 1 FROM questions WHERE id = ?", (question_id,)).fetchone()
        if not exists:
            return jsonify({"error": "Không tìm thấy câu hỏi."}), 404
        saved = conn.execute("SELECT 1 FROM review_items WHERE question_id = ?", (question_id,)).fetchone()
        if saved:
            conn.execute("DELETE FROM review_items WHERE question_id = ?", (question_id,))
            return jsonify({"saved": False})
        conn.execute("INSERT INTO review_items (question_id) VALUES (?)", (question_id,))
        return jsonify({"saved": True})


@app.get("/admin")
def admin():
    query = request.args.get("q", "").strip()
    with db() as conn:
        if query:
            like = f"%{query}%"
            rows = conn.execute("""
                SELECT * FROM questions
                WHERE prompt LIKE ? OR topic LIKE ? OR chapter LIKE ?
                ORDER BY id DESC LIMIT 200
            """, (like, like, like)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM questions ORDER BY id DESC LIMIT 200").fetchall()
    return render_template("admin.html", questions=[question_from_row(r) for r in rows], query=query)


@app.post("/admin/add")
def admin_add():
    raw = {
        "subject": request.form.get("subject", "Sinh học"),
        "chapter": request.form.get("chapter", ""),
        "topic": request.form.get("topic", ""),
        "difficulty": request.form.get("difficulty", "Cơ bản"),
        "prompt": request.form.get("prompt", ""),
        "options": {letter: request.form.get(f"option_{letter}", "") for letter in "ABCD"},
        "answer": request.form.get("answer", ""),
        "explanation": request.form.get("explanation", ""),
    }
    try:
        insert_questions([raw])
        flash("Đã thêm câu hỏi.", "success")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("admin"))


@app.post("/admin/delete/<int:question_id>")
def admin_delete(question_id: int):
    with db() as conn:
        conn.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    flash("Đã xóa câu hỏi.", "success")
    return redirect(url_for("admin"))


@app.post("/admin/import")
def admin_import():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        flash("Hãy chọn tệp JSON hoặc CSV.", "error")
        return redirect(url_for("admin"))
    name = uploaded.filename.lower()
    try:
        text = uploaded.read().decode("utf-8-sig")
        if name.endswith(".json"):
            data = json.loads(text)
            items = data if isinstance(data, list) else data.get("questions", [])
        elif name.endswith(".csv"):
            items = list(csv.DictReader(io.StringIO(text)))
            for item in items:
                if isinstance(item.get("options"), str) and item["options"].strip().startswith("{"):
                    item["options"] = json.loads(item["options"])
        else:
            raise ValueError("Chỉ hỗ trợ tệp .json hoặc .csv.")
        if not isinstance(items, list):
            raise ValueError("Dữ liệu phải là danh sách câu hỏi.")
        count = insert_questions(items)
        flash(f"Đã nhập {count} câu hỏi.", "success")
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError) as exc:
        flash(f"Không thể nhập dữ liệu: {exc}", "error")
    return redirect(url_for("admin"))


@app.get("/admin/export")
def admin_export():
    with db() as conn:
        rows = conn.execute("SELECT * FROM questions ORDER BY id").fetchall()
    items = []
    for row in rows:
        q = question_from_row(row)
        q.pop("id", None)
        q.pop("created_at", None)
        items.append(q)
    return app.response_class(
        json.dumps({"questions": items}, ensure_ascii=False, indent=2),
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=bio_master_questions.json"},
    )


@app.get("/backup")
def backup_database():
    snapshot_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="bio_backup_", suffix=".sqlite3",
                                         dir=INSTANCE_DIR, delete=False) as temp:
            snapshot_path = Path(temp.name)
        source = sqlite3.connect(DB_PATH)
        destination = sqlite3.connect(snapshot_path)
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()
        snapshot = snapshot_path.read_bytes()
    finally:
        if snapshot_path and snapshot_path.exists():
            snapshot_path.unlink()
    return send_file(io.BytesIO(snapshot), as_attachment=True,
                     download_name="bio_master_backup.sqlite3",
                     mimetype="application/vnd.sqlite3")

@app.post("/restore")
def restore_database():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        flash("Hãy chọn tệp sao lưu SQLite.", "error")
        return redirect(url_for("admin"))
    if not uploaded.filename.lower().endswith((".sqlite3", ".db")):
        flash("Tệp khôi phục phải có đuôi .sqlite3 hoặc .db.", "error")
        return redirect(url_for("admin"))

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(prefix="bio_restore_", suffix=".sqlite3",
                                         dir=INSTANCE_DIR, delete=False) as temp:
            temp_path = Path(temp.name)
            uploaded.save(temp)
        check = sqlite3.connect("file:" + str(temp_path) + "?mode=ro", uri=True)
        try:
            integrity = check.execute("PRAGMA integrity_check").fetchone()[0]
            tables = {row[0] for row in check.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()}
            required_columns = {
                "questions": {"id", "subject", "chapter", "topic", "difficulty", "prompt",
                              "options", "answer", "explanation", "created_at"},
                "attempts": {"id", "title", "total", "correct", "score", "answers_json", "created_at"},
                "review_items": {"question_id", "note", "created_at"},
                "study_documents": {"id", "filename", "file_type", "extracted_text",
                                    "char_count", "created_at"},
                "question_drafts": {"id", "document_id", "question_json", "status", "created_at"},
            }
            schema_ok = True
            for table, expected in required_columns.items():
                if table not in tables:
                    schema_ok = False
                    break
                actual = {row[1] for row in check.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()}
                if not expected.issubset(actual):
                    schema_ok = False
                    break
            if integrity != "ok" or not schema_ok:
                raise ValueError("Tệp sao lưu lỗi, thiếu bảng hoặc không đúng cấu trúc BIO MASTER.")
        finally:
            check.close()

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safety_copy = INSTANCE_DIR / ("bio_master_before_restore_" + stamp + ".sqlite3")
        if DB_PATH.exists():
            source = sqlite3.connect(DB_PATH)
            destination = sqlite3.connect(safety_copy)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
        os.replace(temp_path, DB_PATH)
        temp_path = None
        flash("Khôi phục thành công. Bản dữ liệu trước đó: " + safety_copy.name, "success")
    except (sqlite3.Error, OSError, ValueError) as exc:
        flash("Không thể khôi phục dữ liệu: " + str(exc), "error")
    finally:
        if temp_path and temp_path.exists():
            temp_path.unlink()
    return redirect(url_for("admin"))


@app.errorhandler(413)
def too_large(_error):
    flash("Tệp vượt quá giới hạn 20 MB.", "error")
    return redirect(url_for("admin"))


from extra_features import register_extra_routes
register_extra_routes(app, db, normalize_question, insert_questions, BASE_DIR)

with app.app_context():
    init_db()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
