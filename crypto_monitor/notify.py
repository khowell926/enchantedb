"""Pluggable alert delivery: console, file log, and optional webhooks/email.

The design is deliberately extensible — add a channel by subclassing
:class:`Notifier` and appending it in :func:`build_notifiers`.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import requests

from . import ui
from .alerts import Alert

log = logging.getLogger("crypto_monitor.notify")


class Notifier:
    """Base class. ``send`` must never raise — it logs and moves on."""

    name = "base"

    def send(self, alert: Alert) -> None:  # pragma: no cover - abstract
        raise NotImplementedError

    def safe_send(self, alert: Alert) -> None:
        try:
            self.send(alert)
        except Exception as exc:  # a dead webhook must not kill the monitor
            log.warning("%s notifier failed: %s", self.name, exc)


class ConsoleNotifier(Notifier):
    name = "console"

    def __init__(self, config):
        self.config = config

    def send(self, alert: Alert) -> None:
        print(ui.format_alert(alert, self.config.color))
        ui.beep(self.config.sound)


class FileNotifier(Notifier):
    """Append every alert to a timestamped log file."""

    name = "file"

    def __init__(self, config):
        self.path = config.log_file

    def send(self, alert: Alert) -> None:
        line = (f"{alert.timestamp.isoformat()}\t{alert.symbol}\t{alert.code}\t"
                f"{alert.direction}\t{alert.title}\t{alert.detail}\t"
                f"{alert.price:.2f}\n")
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(line)


class DiscordNotifier(Notifier):
    name = "discord"

    def __init__(self, config):
        self.url = config.notifiers.discord_webhook
        self.timeout = config.request_timeout

    def send(self, alert: Alert) -> None:
        emoji = {"bullish": "🟢", "bearish": "🔴", "neutral": "🟡"}[alert.direction]
        content = (f"{emoji} **{alert.symbol} — {alert.title}**\n"
                   f"{alert.detail} @ ${alert.price:,.2f}")
        resp = requests.post(self.url, json={"content": content}, timeout=self.timeout)
        resp.raise_for_status()


class TelegramNotifier(Notifier):
    name = "telegram"

    def __init__(self, config):
        self.token = config.notifiers.telegram_bot_token
        self.chat_id = config.notifiers.telegram_chat_id
        self.timeout = config.request_timeout

    def send(self, alert: Alert) -> None:
        text = (f"{alert.symbol} — {alert.title}\n{alert.detail} "
                f"@ ${alert.price:,.2f}")
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        resp = requests.post(url, json={"chat_id": self.chat_id, "text": text},
                             timeout=self.timeout)
        resp.raise_for_status()


class EmailNotifier(Notifier):
    name = "email"

    def __init__(self, config):
        self.cfg = config.notifiers

    def send(self, alert: Alert) -> None:
        msg = EmailMessage()
        msg["Subject"] = f"[crypto_monitor] {alert.symbol} {alert.title}"
        msg["From"] = self.cfg.email_user
        msg["To"] = self.cfg.email_to
        msg.set_content(f"{alert.detail}\nPrice: ${alert.price:,.2f}\n"
                        f"Time: {alert.timestamp.isoformat()}")
        with smtplib.SMTP(self.cfg.email_smtp_host, self.cfg.email_smtp_port) as s:
            s.starttls()
            if self.cfg.email_user and self.cfg.email_password:
                s.login(self.cfg.email_user, self.cfg.email_password)
            s.send_message(msg)


def build_notifiers(config) -> list[Notifier]:
    """Assemble the active notifier chain from config."""
    notifiers: list[Notifier] = [ConsoleNotifier(config), FileNotifier(config)]
    n = config.notifiers
    if n.discord_webhook:
        notifiers.append(DiscordNotifier(config))
    if n.telegram_bot_token and n.telegram_chat_id:
        notifiers.append(TelegramNotifier(config))
    if n.email_smtp_host and n.email_to:
        notifiers.append(EmailNotifier(config))
    return notifiers


class NotifierHub:
    """Fan an alert out to every configured channel, never raising."""

    def __init__(self, config):
        self.notifiers = build_notifiers(config)

    def dispatch(self, alert: Alert) -> None:
        for notifier in self.notifiers:
            notifier.safe_send(alert)
