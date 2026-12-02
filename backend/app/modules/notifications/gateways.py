"""Push and SMS delivery gateway interfaces and localized template renderer for B12."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from app.core.config import get_settings


class PushGateway(Protocol):
    async def send_push(
        self, token: str, *, title: str, body: str, data: dict[str, Any]
    ) -> str: ...


class SmsGateway(Protocol):
    async def send_sms(self, phone: str, *, message: str) -> str: ...


class StubPushGateway:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_push(self, token: str, *, title: str, body: str, data: dict[str, Any]) -> str:
        ref = f"stub-push-{len(self.sent) + 1}"
        self.sent.append({"token": token, "title": title, "body": body, "data": data, "ref": ref})
        return ref


class StubSmsGateway:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    async def send_sms(self, phone: str, *, message: str) -> str:
        ref = f"stub-sms-{len(self.sent) + 1}"
        self.sent.append({"phone": phone, "message": message, "ref": ref})
        return ref


class FcmPushGateway:
    def __init__(self, server_key: str) -> None:
        self._key = server_key

    async def send_push(self, token: str, *, title: str, body: str, data: dict[str, Any]) -> str:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://fcm.googleapis.com/fcm/send",
                headers={"Authorization": f"key={self._key}"},
                json={"to": token, "notification": {"title": title, "body": body}, "data": data},
            )
            resp.raise_for_status()
            return str(resp.json().get("message_id", "fcm-ok"))


class HttpSmsGateway:
    def __init__(self, url: str, api_key: str) -> None:
        self._url = url
        self._key = api_key

    async def send_sms(self, phone: str, *, message: str) -> str:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                self._url,
                headers={"Authorization": f"Bearer {self._key}"},
                json={"to": phone, "message": message},
            )
            resp.raise_for_status()
            return str(resp.json().get("id", "sms-ok"))


_TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "contribution.reminder": "Equb contribution due soon ({due_on}).",
        "contribution.overdue": "Your Equb contribution is overdue.",
        "payment.verified": "Your payment of {amount} has been verified.",
        "payout.upcoming": "Upcoming Round {round_no} payout scheduled for {due_on}.",
        "payout.completed": "Round {round_no} payout has been completed.",
        "meeting.reminder": "Upcoming group meeting: {title}.",
        "poll.closing_soon": "Poll closing soon: {title}.",
        "group.closure_started": "Closure initiated for {group_name}.",
    },
    "am": {
        "contribution.reminder": "የእቁብ ክፍያ መክፈያ ቀን ({due_on}) ደርሷል።",
        "contribution.overdue": "የእቁብ ክፍያዎ ጊዜው አልፏል።",
        "payment.verified": "የ {amount} ክፍያዎ ተረጋግጧል።",
        "payout.upcoming": "የዙር {round_no} ክፍያ በ {due_on} ይፈጸማል።",
        "payout.completed": "የዙር {round_no} ክፍያ ተፈጽሟል።",
        "meeting.reminder": "የሚመጣ የቡድን ስብሰባ: {title}።",
        "poll.closing_soon": "የምርጫ ጊዜ ሊያበቃ ነው: {title}።",
        "group.closure_started": "የ {group_name} መዝጊያ ሂደት ተጀምሯል።",
    },
}


def render_notification_text(
    template_key: str, params: dict[str, Any], language: str = "en"
) -> str:
    """Render template text safely without leaking sensitive bank references."""
    lang = "am" if language == "am" else "en"
    norm_key = template_key.removeprefix("notif.")
    tpl = _TEMPLATES[lang].get(norm_key) or _TEMPLATES["en"].get(norm_key) or template_key
    safe_params = {
        k: v for k, v in params.items() if k not in ("reference", "bank_reference", "document_url")
    }
    try:
        return tpl.format(**safe_params)
    except (KeyError, ValueError):
        return tpl


def get_push_gateway() -> PushGateway:
    key = get_settings().fcm_server_key.get_secret_value()
    if key and not key.startswith("test-"):
        return FcmPushGateway(key)
    return StubPushGateway()


def get_sms_gateway() -> SmsGateway:
    settings = get_settings()
    key = settings.sms_gateway_api_key.get_secret_value()
    if settings.sms_gateway_url and key and not key.startswith("test-"):
        return HttpSmsGateway(settings.sms_gateway_url, key)
    return StubSmsGateway()
