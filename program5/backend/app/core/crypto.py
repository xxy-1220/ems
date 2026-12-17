import base64

from cryptography.hazmat.primitives.ciphers.aead import AESSIV

from app.core.config import get_settings


def _key() -> bytes:
    return base64.urlsafe_b64decode(get_settings().phone_aes_key)


def encrypt_phone(phone: str) -> str:
    """确定性加密：同一手机号恒得同一密文，phone 列的唯一索引才有意义。"""
    cipher = AESSIV(_key())
    return base64.urlsafe_b64encode(cipher.encrypt(phone.encode("utf-8"), None)).decode("ascii")


def decrypt_phone(cipher_text: str) -> str:
    cipher = AESSIV(_key())
    return cipher.decrypt(base64.urlsafe_b64decode(cipher_text.encode("ascii")), None).decode("utf-8")


def phone_tail(phone: str) -> str:
    return phone[-4:]


def mask_phone_tail(tail: str) -> str:
    """对外展示只保留后四位（PRD BR-12：默认脱敏）。"""
    return f"****{tail}"
