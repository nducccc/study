from __future__ import annotations

import json
import sqlite3
import urllib.error
import urllib.request
from typing import Any, Callable

from flask import flash, redirect, render_template, request, url_for


def register_ollama_routes(app, db: Callable[[], sqlite3.Connection],
                           normalize_question: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS question_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER REFERENCES study_documents(id) ON DELETE SET NULL,
                question_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

    @app.get("/drafts")
    def drafts():
        with db() as conn:
            rows = conn.execute("""
                SELECT d.*, s.filename AS document_name
                FROM question_drafts d LEFT JOIN study_documents s ON s.id=d.document_id
                ORDER BY d.id DESC
            """).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["question"] = json.loads(item.pop("question_json"))
            items.append(item)
        return render_template("drafts.html", drafts=items)

    @app.post("/documents/<int:document_id>/generate")
    def generate_drafts(document_id: int):
        with db() as conn:
            document = conn.execute("SELECT * FROM study_documents WHERE id=?", (document_id,)).fetchone()
        if not document:
            flash("Không tìm thấy tài liệu.", "error")
            return redirect(url_for("documents"))
        model = request.form.get("model", "qwen2.5:3b").strip()[:100] or "qwen2.5:3b"
        try:
            amount = max(1, min(20, int(request.form.get("amount", 5))))
        except ValueError:
            amount = 5
        prompt = (
            "Bạn là trợ lý soạn câu hỏi Sinh học phổ thông. Chỉ sử dụng thông tin trong NGUỒN, "
            "không tự bịa dữ kiện. Nếu nguồn không đủ, hãy tạo ít câu hơn. "
            "Trả về JSON dạng {\\"questions\\":[{\\"subject\\":\\"Sinh học\\","
            "\\"chapter\\":\\"\\",\\"topic\\":\\"\\",\\"difficulty\\":\\"Cơ bản\\","
            "\\"prompt\\":\\"...\\",\\"options\\":{\\"A\\":\\"...\\","
            "\\"B\\":\\"...\\",\\"C\\":\\"...\\",\\"D\\":\\"...\\"},"
            "\\"answer\\":\\"A\\",\\"explanation\\":\\"...\\"}]}. "
            f"Tạo tối đa {amount} câu, mỗi câu có 4 phương án và một đáp án đúng. "
            "Lời giải phải dựa trên nguồn.\nNGUỒN:\n" + document["extracted_text"][:24000]
        )
        body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"},
                          ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=180) as response:
                result = json.loads(response.read().decode("utf-8"))
            generated = json.loads(result.get("response", "{}"))
            raw = generated.get("questions", [])
            if not isinstance(raw, list):
                raise ValueError("AI không trả về danh sách câu hỏi.")
            prepared = [normalize_question(q) for q in raw[:amount]]
            if not prepared:
                raise ValueError("Không tạo được câu hỏi hợp lệ từ nội dung này.")
            with db() as conn:
                for question in prepared:
                    conn.execute("INSERT INTO question_drafts (document_id,question_json) VALUES (?,?)",
                                 (document_id, json.dumps(question, ensure_ascii=False)))
            flash(f"Đã tạo {len(prepared)} câu hỏi nháp. Hãy kiểm tra trước khi duyệt.", "success")
            return redirect(url_for("drafts"))
        except urllib.error.URLError:
            flash("Không kết nối được Ollama tại 127.0.0.1:11434. Hãy mở Ollama và kiểm tra model.", "error")
        except (TimeoutError, json.JSONDecodeError, ValueError, KeyError) as exc:
            flash(f"Không thể tạo câu hỏi: {exc}", "error")
        return redirect(url_for("document_detail", document_id=document_id))

    @app.post("/drafts/<int:draft_id>/approve")
    def approve_draft(draft_id: int):
        with db() as conn:
            row = conn.execute("SELECT * FROM question_drafts WHERE id=? AND status='pending'",
                               (draft_id,)).fetchone()
            if not row:
                flash("Không tìm thấy câu hỏi nháp đang chờ duyệt.", "error")
                return redirect(url_for("drafts"))
            question = normalize_question(json.loads(row["question_json"]))
            conn.execute("""
                INSERT INTO questions (subject,chapter,topic,difficulty,prompt,options,answer,explanation)
                VALUES (?,?,?,?,?,?,?,?)
            """, (question["subject"], question["chapter"], question["topic"], question["difficulty"],
                  question["prompt"], json.dumps(question["options"], ensure_ascii=False),
                  question["answer"], question["explanation"]))
            conn.execute("UPDATE question_drafts SET status='approved' WHERE id=?", (draft_id,))
        flash("Đã duyệt và thêm câu hỏi vào ngân hàng.", "success")
        return redirect(url_for("drafts"))

    @app.post("/drafts/<int:draft_id>/delete")
    def delete_draft(draft_id: int):
        with db() as conn:
            conn.execute("DELETE FROM question_drafts WHERE id=?", (draft_id,))
        flash("Đã xóa câu hỏi nháp.", "success")
        return redirect(url_for("drafts"))
