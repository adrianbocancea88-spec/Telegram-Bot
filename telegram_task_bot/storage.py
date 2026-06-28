from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


MAX_TASK_LENGTH = 500


class TaskStoreError(RuntimeError):
    """Raised when the task store cannot be loaded or saved."""


@dataclass(frozen=True)
class Task:
    id: int
    text: str
    created_at: str

    @classmethod
    def from_dict(cls, data: Any) -> "Task":
        if not isinstance(data, dict):
            raise ValueError("Task data must be a JSON object.")

        task_id = data.get("id")
        text = data.get("text")
        created_at = data.get("created_at")

        if not isinstance(task_id, int):
            raise ValueError("Task ID must be an integer.")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Task text must be a non-empty string.")
        if not isinstance(created_at, str) or not created_at.strip():
            raise ValueError("Task created_at must be a non-empty string.")

        return cls(id=task_id, text=text, created_at=created_at)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "created_at": self.created_at,
        }


class TaskStore:
    """JSON-backed task store grouped by Telegram chat ID."""

    def __init__(self, file_path: str | Path) -> None:
        self.file_path = Path(file_path)
        self._lock = threading.RLock()
        self._tasks_by_chat: dict[str, list[Task]] = {}
        self._next_ids: dict[str, int] = {}
        self.load()

    def load(self) -> None:
        """Load tasks from JSON, creating an empty file when needed."""
        with self._lock:
            if not self.file_path.exists():
                self.file_path.parent.mkdir(parents=True, exist_ok=True)
                self._tasks_by_chat = {}
                self._next_ids = {}
                self.save()
                return

            try:
                raw = json.loads(self.file_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise TaskStoreError(f"Invalid JSON in {self.file_path}: {exc}") from exc
            except OSError as exc:
                raise TaskStoreError(f"Could not read {self.file_path}: {exc}") from exc

            tasks_by_chat, next_ids = self._parse_store(raw)
            self._tasks_by_chat = tasks_by_chat
            self._next_ids = next_ids

    def list_tasks(self, chat_id: int) -> list[Task]:
        with self._lock:
            return list(self._tasks_by_chat.get(self._chat_key(chat_id), []))

    def add_task(self, chat_id: int, task_text: str) -> Task:
        normalized_text = validate_task_text(task_text)

        with self._lock:
            chat_key = self._chat_key(chat_id)
            next_id = self._next_ids.get(chat_key, 1)
            task = Task(
                id=next_id,
                text=normalized_text,
                created_at=datetime.now(timezone.utc).isoformat(),
            )

            self._tasks_by_chat.setdefault(chat_key, []).append(task)
            self._next_ids[chat_key] = next_id + 1
            self.save()
            return task

    def delete_task(self, chat_id: int, task_id: int) -> Task | None:
        if task_id <= 0:
            raise ValueError("Task ID must be a positive number.")

        with self._lock:
            chat_key = self._chat_key(chat_id)
            tasks = self._tasks_by_chat.get(chat_key, [])

            for index, task in enumerate(tasks):
                if task.id == task_id:
                    deleted = tasks.pop(index)
                    self.save()
                    return deleted

            return None

    def save(self) -> None:
        """Save tasks using an atomic replace."""
        with self._lock:
            self.file_path.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "chats": {
                    chat_id: [task.to_dict() for task in tasks]
                    for chat_id, tasks in self._tasks_by_chat.items()
                },
                "next_ids": self._next_ids,
            }

            temp_path = self.file_path.with_suffix(f"{self.file_path.suffix}.tmp")
            try:
                temp_path.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                os.replace(temp_path, self.file_path)
            except OSError as exc:
                raise TaskStoreError(f"Could not save {self.file_path}: {exc}") from exc

    @staticmethod
    def _chat_key(chat_id: int) -> str:
        return str(chat_id)

    @staticmethod
    def _parse_store(raw: Any) -> tuple[dict[str, list[Task]], dict[str, int]]:
        if raw in (None, ""):
            return {}, {}
        if not isinstance(raw, dict):
            raise TaskStoreError("Task file must contain a JSON object.")

        raw_chats = raw.get("chats", {})
        raw_next_ids = raw.get("next_ids", {})
        if not isinstance(raw_chats, dict):
            raise TaskStoreError("'chats' must be a JSON object.")
        if not isinstance(raw_next_ids, dict):
            raise TaskStoreError("'next_ids' must be a JSON object.")

        tasks_by_chat: dict[str, list[Task]] = {}
        next_ids: dict[str, int] = {}

        for chat_id, raw_tasks in raw_chats.items():
            if not isinstance(chat_id, str):
                raise TaskStoreError("Chat IDs must be strings.")
            if not isinstance(raw_tasks, list):
                raise TaskStoreError(f"Tasks for chat {chat_id} must be a list.")

            try:
                tasks = [Task.from_dict(task_data) for task_data in raw_tasks]
            except ValueError as exc:
                raise TaskStoreError(f"Invalid task data for chat {chat_id}: {exc}") from exc
            tasks_by_chat[chat_id] = tasks

            saved_next_id = raw_next_ids.get(chat_id)
            highest_task_id = max((task.id for task in tasks), default=0)
            next_ids[chat_id] = (
                saved_next_id
                if isinstance(saved_next_id, int) and saved_next_id > highest_task_id
                else highest_task_id + 1
            )

        return tasks_by_chat, next_ids


def validate_task_text(task_text: str) -> str:
    if not isinstance(task_text, str):
        raise ValueError("Task text must be a string.")

    normalized = " ".join(task_text.strip().split())
    if not normalized:
        raise ValueError("Please provide a task, for example: /add Buy milk")
    if len(normalized) > MAX_TASK_LENGTH:
        raise ValueError(f"Tasks must be {MAX_TASK_LENGTH} characters or fewer.")

    return normalized


def parse_task_id(raw_task_id: str) -> int:
    if not raw_task_id or not raw_task_id.strip():
        raise ValueError("Please provide a task ID, for example: /delete 2")

    try:
        task_id = int(raw_task_id.strip())
    except ValueError as exc:
        raise ValueError("Task ID must be a number, for example: /delete 2") from exc

    if task_id <= 0:
        raise ValueError("Task ID must be a positive number.")

    return task_id
