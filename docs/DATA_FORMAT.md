# Định dạng dữ liệu câu hỏi

Tệp JSON có thể là một mảng câu hỏi hoặc object có khóa `questions`.

```json
{
  "questions": [
    {
      "subject": "Sinh học",
      "chapter": "Di truyền học",
      "topic": "DNA",
      "difficulty": "Cơ bản",
      "prompt": "Câu hỏi ở đây?",
      "options": {"A": "Phương án A", "B": "Phương án B", "C": "Phương án C", "D": "Phương án D"},
      "answer": "A",
      "explanation": "Giải thích đáp án."
    }
  ]
}
```

CSV cần các cột `prompt`, `options`, `answer`. Cột options là JSON object. Các cột tùy chọn gồm subject, chapter, topic, difficulty, explanation.
