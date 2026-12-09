"""Local todos and calendar-importable reminder files."""

import os
import sqlite3
import uuid
from difflib import SequenceMatcher
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional


def _data_directory() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        raise OSError("Local application data folder is unavailable.")
    directory = Path(local_app_data) / "LocalPilot"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _connect():
    connection = sqlite3.connect(_data_directory() / "todos.sqlite3", timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute(
        """CREATE TABLE IF NOT EXISTS todos (
            todo_id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            due_at TEXT,
            created_at TEXT NOT NULL,
            completed INTEGER NOT NULL DEFAULT 0
        )"""
    )
    return connection


def add_todo(title: str, due_at: Optional[str] = None) -> dict:
    if not title or not title.strip():
        raise ValueError("Todo title cannot be empty.")
    title = _correct_common_task_typo(title.strip())
    with _connect() as connection:
        cursor = connection.execute(
            "INSERT INTO todos(title, due_at, created_at) VALUES (?, ?, ?)",
            (title.strip(), due_at, datetime.now(timezone.utc).isoformat()),
        )
        row = connection.execute(
            "SELECT * FROM todos WHERE todo_id = ?",
            (cursor.lastrowid,),
        ).fetchone()
        return dict(row)


def list_todos(include_completed: bool = False) -> list[dict]:
    with _connect() as connection:
        query = "SELECT * FROM todos"
        if not include_completed:
            query += " WHERE completed = 0"
        query += " ORDER BY completed, due_at IS NULL, due_at, todo_id"
        return [dict(row) for row in connection.execute(query).fetchall()]


def complete_todo(title: str) -> dict:
    if not title or not title.strip():
        raise ValueError("Todo title cannot be empty.")
    with _connect() as connection:
        rows = connection.execute(
            "SELECT * FROM todos WHERE completed = 0 AND lower(title) = lower(?)",
            (title.strip(),),
        ).fetchall()
        if not rows:
            raise FileNotFoundError("No active todo matched that title.")
        if len(rows) > 1:
            raise ValueError("Several todos have that title; make the title unique.")
        connection.execute(
            "UPDATE todos SET completed = 1 WHERE todo_id = ?",
            (rows[0]["todo_id"],),
        )
        completed = connection.execute(
            "SELECT * FROM todos WHERE todo_id = ?",
            (rows[0]["todo_id"],),
        ).fetchone()
        return dict(completed)


def update_todo(todo_id: int, title: Optional[str] = None, completed: Optional[bool] = None) -> dict:
    if title is not None and not title.strip():
        raise ValueError("Todo title cannot be empty.")
    if title is None and completed is None:
        raise ValueError("Provide a todo title or completion state to update.")
    with _connect() as connection:
        existing = connection.execute("SELECT * FROM todos WHERE todo_id = ?", (todo_id,)).fetchone()
        if existing is None:
            raise FileNotFoundError("Todo item not found.")
        new_title = title.strip() if title is not None else existing["title"]
        new_completed = int(completed) if completed is not None else existing["completed"]
        connection.execute(
            "UPDATE todos SET title = ?, completed = ? WHERE todo_id = ?",
            (new_title, new_completed, todo_id),
        )
        return dict(connection.execute("SELECT * FROM todos WHERE todo_id = ?", (todo_id,)).fetchone())


def delete_todo_by_id(todo_id: int) -> dict:
    with _connect() as connection:
        row = connection.execute("SELECT * FROM todos WHERE todo_id = ?", (todo_id,)).fetchone()
        if row is None:
            raise FileNotFoundError("Todo item not found.")
        connection.execute("DELETE FROM todos WHERE todo_id = ?", (todo_id,))
        return dict(row)


def delete_todo(title: Optional[str] = None, first: bool = False) -> dict:
    with _connect() as connection:
        if first:
            row = connection.execute(
                "SELECT * FROM todos WHERE completed = 0 ORDER BY due_at IS NULL, due_at, todo_id LIMIT 1"
            ).fetchone()
        else:
            rows = connection.execute(
                "SELECT * FROM todos WHERE lower(title) = lower(?)",
                (title.strip(),),
            ).fetchall()
            if not rows:
                raise FileNotFoundError("No todo matched that title.")
            if len(rows) > 1:
                raise ValueError("Several todos have that title; specify a unique title.")
            row = rows[0]
        if row is None:
            raise FileNotFoundError("There are no active todos to delete.")
        connection.execute("DELETE FROM todos WHERE todo_id = ?", (row["todo_id"],))
        return dict(row)


def delete_all_todos() -> dict:
    with _connect() as connection:
        cursor = connection.execute("DELETE FROM todos")
        return {"deleted_count": cursor.rowcount}


def _correct_common_task_typo(title: str) -> str:
    words = title.split()
    corrected = []
    canonical_terms = ("leetcode",)
    for word in words:
        normalized = word.casefold().strip(".,!?;:")
        best = max(
            canonical_terms,
            key=lambda candidate: SequenceMatcher(None, normalized, candidate, autojunk=False).ratio(),
        )
        score = SequenceMatcher(None, normalized, best, autojunk=False).ratio()
        corrected.append(best if len(normalized) >= 7 and score >= 0.82 else word)
    return " ".join(corrected)


def _escape_ics(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def create_calendar_reminder(
    title: str,
    reminder_at: str,
    reminder_minutes: int = 10,
) -> dict:
    if not title or not title.strip():
        raise ValueError("Reminder title cannot be empty.")
    event_time = datetime.fromisoformat(reminder_at)
    if event_time.tzinfo is None or event_time.utcoffset() is None:
        raise ValueError("Reminder time must include a timezone offset.")
    event_time = event_time.astimezone(timezone.utc)
    if event_time <= datetime.now(timezone.utc):
        raise ValueError("Reminder time must be in the future.")
    if not 0 <= reminder_minutes <= 10080:
        raise ValueError("Reminder lead time must be between 0 and 10080 minutes.")

    uid = f"{uuid.uuid4()}@localpilot"
    dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    start = event_time.strftime("%Y%m%dT%H%M%SZ")
    end = (event_time + timedelta(minutes=15)).strftime("%Y%m%dT%H%M%SZ")
    escaped_title = _escape_ics(title.strip())
    ics = "\r\n".join([
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//LocalPilot//Reminder//EN",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{start}",
        f"DTEND:{end}",
        f"SUMMARY:{escaped_title}",
        "BEGIN:VALARM",
        f"TRIGGER:-PT{reminder_minutes}M",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{escaped_title}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
        "",
    ])

    output_dir = _data_directory() / "calendar-imports"
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = "".join(character for character in title[:50] if character.isalnum() or character in " -_").strip()
    file_path = output_dir / f"{safe_name or 'reminder'}-{uid[:8]}.ics"
    file_path.write_text(ics, encoding="utf-8", newline="")
    if os.name == "nt":
        os.startfile(str(file_path))

    return {
        "title": title.strip(),
        "reminder_at": event_time.isoformat(),
        "file_path": str(file_path),
        "calendar_import_required": True,
    }
