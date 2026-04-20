import re
from typing import Optional, Tuple

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_email(email: str) -> Tuple[bool, Optional[str]]:
    e = (email or "").strip()
    if not e:
        return False, "Email is required"
    if not EMAIL_RE.match(e):
        return False, "Invalid email format"
    return True, None


def validate_password(password: str, min_len: int = 6) -> Tuple[bool, Optional[str]]:
    if not password:
        return False, "Password is required"
    if len(password) < min_len:
        return False, f"Password must be at least {min_len} characters"
    return True, None


def validate_phone(phone: str) -> Tuple[bool, Optional[str]]:
    p = (phone or "").strip()
    if not p:
        return False, "Phone is required"
    digits = re.sub(r"\D", "", p)
    if len(digits) < 8:
        return False, "Enter a valid phone number"
    return True, None


def validate_name(name: str) -> Tuple[bool, Optional[str]]:
    n = (name or "").strip()
    if len(n) < 2:
        return False, "Name must be at least 2 characters"
    return True, None
