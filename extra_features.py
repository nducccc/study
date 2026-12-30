from __future__ import annotations

import io
import sqlite3
from pathlib import Path
from typing import Any, Callable

from flask import flash, redirect, render_template, request, url_for


def register_extra_routes(
    app,
    db: Callable[[], sqlite3.Connection],
    normalize_question: Callable[[dict[str, Any]], dict[str, Any]],
    insert_questions: Callable[[list[dict[str, Any]]], int],
    base_dir: Path,
) -> None:
    with db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS study_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            file_type TEXT NOT NULL,
            extracted_text TEXT NOT NULL,
            char_count INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)

    @app.route("/admin/edit/<int:question_id>", methods=["GET", "POST"])
    def admin_edit(question_id: int):
        with db() as conn:
            row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        if not row:
            flash("Không tìm thấy câu hỏi.", "error")
            return redirect(url_for("admin"))
        question = dict(row)
        import json
        question["options"] = json.loads(question["options"])
        if request.method == "POST":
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
                q = normalize_question(raw)
                with db() as conn:
                    conn.execute("""
                        UPDATE questions SET subject=?, chapter=?, topic=?, difficulty=?,
                        prompt=?, options=?, answer=?, explanation=? WHERE id=?
                    """, (q["subject"], q["chapter"], q["topic"], q["difficulty"],
                          q["prompt"], json.dumps(q["options"], ensure_ascii=False),
                          q["answer"], q["explanation"], question_id))
                flash("Đã cập nhật câu hỏi.", "success")
                return redirect(url_for("admin"))
            except ValueError as exc:
                flash(str(exc), "error")
        return render_template("edit_question.html", question=question)

    @app.get("/analytics")
    def analytics():
        with db() as conn:
            totals = conn.execute("""
                SELECT COUNT(*) AS attempts, COALESCE(AVG(score),0) AS average,
                COALESCE(MAX(score),0) AS best, COALESCE(SUM(correct),0) AS correct,
                COALESCE(SUM(total),0) AS answered FROM attempts
            """).fetchone()
            recent = conn.execute("""
                SELECT date(created_at) AS day, ROUND(AVG(score),2) AS average,
                COUNT(*) AS attempts FROM attempts
                GROUP BY date(created_at) ORDER BY day DESC LIMIT 14
            """).fetchall()
            chapters = conn.execute("""
                SELECT chapter, COUNT(*) AS amount FROM questions
                WHERE chapter <> '' GROUP BY chapter ORDER BY amount DESC
            """).fetchall()
            saved = conn.execute("SELECT COUNT(*) FROM review_items").fetchone()[0]
        return render_template("analytics.html", totals=totals, recent=recent,
                               chapters=chapters, saved=saved)

    @app.route("/documents", methods=["GET", "POST"])
    def documents():
        if request.method == "POST":
            uploaded = request.files.get("file")
            if not uploaded or not uploaded.filename:
                flash("Hãy chọn tệp PDF hoặc DOCX.", "error")
                return redirect(url_for("documents"))
            filename = Path(uploaded.filename).name
            suffix = Path(filename).suffix.lower()
            raw = uploaded.read()
            try:
                if suffix == ".pdf":
                    from pypdf import PdfReader
                    reader = PdfReader(io.BytesIO(raw))
                    text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
                    file_type = "PDF"
                elif suffix == ".docx":
                    from docx import Document
                    document = Document(io.BytesIO(raw))
                    paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
                    for table in document.tables:
                        for row in table.rows:
                            paragraphs.append(" | ".join(cell.text for cell in row.cells))
                    text = "\n".join(paragraphs)
                    file_type = "DOCX"
                else:
                    raise ValueError("Chỉ hỗ trợ PDF và DOCX.")
                if not text.strip():
                    raise ValueError("Không trích xuất được văn bản. Tệp có thể là bản scan hoặc chỉ chứa hình ảnh.")
                with db() as conn:
                    conn.execute("""
                        INSERT INTO study_documents (filename,file_type,extracted_text,char_count)
                        VALUES (?,?,?,?)
                    """, (filename, file_type, text, len(text)))
                flash(f"Đã đọc {file_type}: trích xuất {len(text):,} ký tự.", "success")
            except ImportError:
                flash("Thiếu thư viện đọc tài liệu. Hãy cài requirements.txt rồi thử lại.", "error")
            except Exception as exc:
                flash(f"Không thể đọc tài liệu: {exc}", "error")
            return redirect(url_for("documents"))
        with db() as conn:
            rows = conn.execute("""
                SELECT id,filename,file_type,char_count,created_at
                FROM study_documents ORDER BY id DESC
            """).fetchall()
        return render_template("documents.html", documents=rows)

    @app.get("/documents/<int:document_id>")
    def document_detail(document_id: int):
        with db() as conn:
            item = conn.execute("SELECT * FROM study_documents WHERE id=?", (document_id,)).fetchone()
        if not item:
            flash("Không tìm thấy tài liệu.", "error")
            return redirect(url_for("documents"))
        return render_template("document_detail.html", document=item)

    @app.post("/documents/<int:document_id>/delete")
    def document_delete(document_id: int):
        with db() as conn:
            conn.execute("DELETE FROM study_documents WHERE id=?", (document_id,))
        flash("Đã xóa tài liệu đã lưu.", "success")
        return redirect(url_for("documents"))

    from ollama_features import register_ollama_routes
    register_ollama_routes(app, db, normalize_question)
