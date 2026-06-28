import json
import tempfile
import unittest
from pathlib import Path

from telegram_task_bot.storage import TaskStore, parse_task_id, validate_task_text


class TaskStoreTest(unittest.TestCase):
    def test_add_list_and_delete_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            store = TaskStore(Path(tmp_dir) / "tasks.json")

            first = store.add_task(123, "  Buy   milk  ")
            second = store.add_task(123, "Read docs")

            self.assertEqual(first.id, 1)
            self.assertEqual(first.text, "Buy milk")
            self.assertEqual(second.id, 2)
            self.assertEqual([task.text for task in store.list_tasks(123)], ["Buy milk", "Read docs"])

            deleted = store.delete_task(123, 1)

            self.assertIsNotNone(deleted)
            self.assertEqual([task.id for task in store.list_tasks(123)], [2])

    def test_persists_tasks_to_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            path = Path(tmp_dir) / "tasks.json"
            TaskStore(path).add_task(999, "Persist me")

            raw = json.loads(path.read_text(encoding="utf-8"))
            reloaded = TaskStore(path)

            self.assertIn("999", raw["chats"])
            self.assertEqual(reloaded.list_tasks(999)[0].text, "Persist me")

    def test_validate_task_text_rejects_blank(self) -> None:
        with self.assertRaises(ValueError):
            validate_task_text("   ")

    def test_parse_task_id_rejects_invalid_values(self) -> None:
        for raw_value in ["", "abc", "0", "-4"]:
            with self.subTest(raw_value=raw_value):
                with self.assertRaises(ValueError):
                    parse_task_id(raw_value)


if __name__ == "__main__":
    unittest.main()
