from __future__ import annotations

import logging
import os
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from telegram_task_bot.storage import TaskStore, TaskStoreError, parse_task_id


DEFAULT_TASKS_FILE = Path("data/tasks.json")
LOGGER = logging.getLogger(__name__)


HELP_TEXT = """Available commands:

/start - Start the bot
/help - Show this help message
/add <task> - Add a task
/list - List your tasks
/delete <id> - Delete a task
"""


def get_command_payload(update: Update) -> str:
    if update.message is None or update.message.text is None:
        return ""

    _, separator, payload = update.message.text.partition(" ")
    return payload.strip() if separator else ""


def get_store(context: ContextTypes.DEFAULT_TYPE) -> TaskStore:
    store = context.application.bot_data.get("store")
    if not isinstance(store, TaskStore):
        raise TaskStoreError("Task store is not configured.")
    return store


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    await update.message.reply_text(
        "Hi! I can keep a simple task list for this chat.\n\n"
        "Try /add Buy milk, then /list."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    await update.message.reply_text(HELP_TEXT)


async def add_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None:
        return

    try:
        store = get_store(context)
        task = store.add_task(update.effective_chat.id, get_command_payload(update))
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    except TaskStoreError:
        LOGGER.exception("Failed to add task")
        await update.message.reply_text("Sorry, I could not save that task right now.")
        return

    await update.message.reply_text(f"Added task #{task.id}: {task.text}")


async def list_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None:
        return

    try:
        tasks = get_store(context).list_tasks(update.effective_chat.id)
    except TaskStoreError:
        LOGGER.exception("Failed to list tasks")
        await update.message.reply_text("Sorry, I could not load your tasks right now.")
        return

    if not tasks:
        await update.message.reply_text("You do not have any tasks yet. Add one with /add <task>.")
        return

    lines = ["Your tasks:"]
    lines.extend(f"{task.id}. {task.text}" for task in tasks)
    await update.message.reply_text("\n".join(lines))


async def delete_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat is None or update.message is None:
        return

    try:
        task_id = parse_task_id(get_command_payload(update))
        deleted = get_store(context).delete_task(update.effective_chat.id, task_id)
    except ValueError as exc:
        await update.message.reply_text(str(exc))
        return
    except TaskStoreError:
        LOGGER.exception("Failed to delete task")
        await update.message.reply_text("Sorry, I could not delete that task right now.")
        return

    if deleted is None:
        await update.message.reply_text(f"I could not find task #{task_id}.")
        return

    await update.message.reply_text(f"Deleted task #{deleted.id}: {deleted.text}")


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    await update.message.reply_text("Unknown command. Use /help to see what I can do.")


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    LOGGER.exception("Unhandled Telegram bot error", exc_info=context.error)

    if isinstance(update, Update) and update.message is not None:
        await update.message.reply_text("Something went wrong. Please try again.")


def build_application(token: str, tasks_file: str | Path = DEFAULT_TASKS_FILE) -> Application:
    store = TaskStore(tasks_file)
    application = ApplicationBuilder().token(token).build()
    application.bot_data["store"] = store

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("add", add_command))
    application.add_handler(CommandHandler("list", list_command))
    application.add_handler(CommandHandler("delete", delete_command))
    application.add_handler(MessageHandler(filters.COMMAND, unknown_command))
    application.add_error_handler(error_handler)

    return application


def read_settings() -> tuple[str, Path]:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is required.")

    tasks_file = Path(os.getenv("TASKS_FILE", str(DEFAULT_TASKS_FILE)))
    return token, tasks_file


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    token, tasks_file = read_settings()
    application = build_application(token, tasks_file)
    LOGGER.info("Starting bot with task file: %s", tasks_file)
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
