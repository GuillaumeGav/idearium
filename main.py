import logging
import os

from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler

from src.bot.handlers import start

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main() -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is not set in .env")

    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))

    logger.info("Bot started. Polling...")
    app.run_polling()


if __name__ == "__main__":
    main()
