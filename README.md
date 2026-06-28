# Telegram Task Bot

A clean Python Telegram bot that stores per-chat tasks in a JSON file.

## Commands

- `/start` - welcome message and quick usage.
- `/help` - command reference.
- `/add <task>` - add a task.
- `/list` - show saved tasks.
- `/delete <id>` - delete a task by ID.

## Setup

This project expects Python 3.10 or newer.

1. Create a bot with [BotFather](https://t.me/BotFather) and copy the token.
2. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Set the token:

   ```powershell
   $env:TELEGRAM_BOT_TOKEN="your-token"
   ```

5. Run the bot:

   ```powershell
   python -m telegram_task_bot.bot
   ```

By default, tasks are stored in `data/tasks.json`. You can choose another path with:

```powershell
$env:TASKS_FILE="C:\path\to\tasks.json"
```

## Test

The storage layer has unit tests that do not require Telegram credentials:

```powershell
python -m unittest discover -s tests
```
