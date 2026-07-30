from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from functools import partial

from telegram import Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from app.agent import DataAnalysisAgent
from app.config import Settings
from app.database import Database
from app.processor import MessageProcessor

logger = logging.getLogger(__name__)


class TelegramBotService:
    def __init__(self, *, settings: Settings, database: Database, agent: DataAnalysisAgent):
        self.settings = settings
        self.application = Application.builder().token(settings.telegram_bot_token).build()
        self.application.add_handler(MessageHandler(filters.TEXT, self.handle_text))
        self.processor = MessageProcessor(
            settings=settings,
            database=database,
            agent=agent,
        )
        self._chat_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._polling_started = False
        self._application_started = False

    async def start(self) -> None:
        await self.application.initialize()
        if self.application.updater is None:
            raise RuntimeError("Telegram updater was not created")
        try:
            await self.application.updater.start_polling(
                allowed_updates=Update.ALL_TYPES,
                drop_pending_updates=False,
            )
            self._polling_started = True
            await self.application.start()
            self._application_started = True
        except Exception:
            if self._polling_started:
                await self.application.updater.stop()
                self._polling_started = False
            await self.application.shutdown()
            raise
        logger.info("Telegram long polling started")

    async def stop(self) -> None:
        if self.application.updater is not None and self._polling_started:
            await self.application.updater.stop()
            self._polling_started = False
        if self._application_started:
            await self.application.stop()
            self._application_started = False
        await self.application.shutdown()
        logger.info("Telegram bot stopped")

    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        del context
        message = update.effective_message
        user = update.effective_user
        chat = update.effective_chat
        if message is None or user is None or chat is None or message.text is None:
            return

        allowed = self.settings.allowed_user_id_set
        if allowed and user.id not in allowed:
            logger.warning("Ignoring unauthorized Telegram user_id=%s", user.id)
            return

        async with self._chat_locks[chat.id]:
            send_reply = partial(
                message.reply_text,
                disable_web_page_preview=True,
            )
            await self.processor.process_message(
                chat_id=chat.id,
                user_id=user.id,
                message_id=message.message_id,
                text=message.text,
                send_reply=send_reply,
            )
