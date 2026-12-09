"""WhatsApp consent and phone masking helpers."""

from app.models.user import User


def whatsapp_opted_in(user: User) -> bool:
    """True only when opt-in is recorded and no later opt-out exists."""
    if user.whatsapp_opt_in_at is None:
        return False
    if user.whatsapp_opt_out_at is None:
        return True
    return user.whatsapp_opt_in_at > user.whatsapp_opt_out_at


def mask_phone(phone: str | None) -> str | None:
    """Keep the country prefix and last two digits, hide the middle."""
    if not phone:
        return None
    digits = phone.strip()
    if len(digits) <= 5:
        return "*" * len(digits)
    prefix = digits[:3] if digits.startswith("+") else ""
    suffix = digits[-2:]
    hidden = max(2, len(digits) - len(prefix) - len(suffix))
    return f"{prefix}{'*' * hidden}{suffix}"


def mask_phone_in_text(text: str | None, phone: str | None) -> str | None:
    """Remove a raw phone number from a log or error string."""
    if not text or not phone:
        return text
    return text.replace(phone, mask_phone(phone) or "***")
