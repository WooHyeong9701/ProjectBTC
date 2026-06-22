from __future__ import annotations

import requests

from .config import Settings


class TelegramNotifier:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.telegram_bot_token and self.settings.telegram_chat_id)

    def send(self, message: str) -> bool:
        if not self.configured:
            return False

        url = f"https://api.telegram.org/bot{self.settings.telegram_bot_token}/sendMessage"
        response = requests.post(
            url,
            json={
                "chat_id": self.settings.telegram_chat_id,
                "text": message,
                "disable_web_page_preview": True,
            },
            timeout=self.settings.request_timeout_sec,
        )
        response.raise_for_status()
        return True

