"""Windows current-user data protection for local secrets and face samples."""
import base64
import win32crypt

PREFIX = b"ClassSense-DPAPI-1:"


def protect(blob):
    encrypted = win32crypt.CryptProtectData(blob, "ClassSense", None, None, None, 1)
    return PREFIX + encrypted


def unprotect(blob):
    if not blob.startswith(PREFIX):
        return blob
    return win32crypt.CryptUnprotectData(blob[len(PREFIX):], None, None, None, 1)[1]


def encode_setting(value):
    if not value:
        return ""
    return "dpapi:" + base64.b64encode(protect(value.encode("utf8"))).decode("ascii")


def decode_setting(value):
    if not isinstance(value, str):
        raise ValueError("Expected a text setting.")
    if not value.startswith("dpapi:"):
        return value
    return unprotect(base64.b64decode(value[6:], validate=True)).decode("utf8")
