"""Application settings, read once from the environment (see `.env.example`)."""
import base64
import binascii
import re
from datetime import timedelta
from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DURATION = re.compile(r"([0-9]+)(ms|s|m|h|d)?")
_DURATION_UNITS = {
    "ms": timedelta(milliseconds=1),
    "s": timedelta(seconds=1),
    "m": timedelta(minutes=1),
    "h": timedelta(hours=1),
    "d": timedelta(days=1),
}
# RFC 7518: an HS256 key has at least 256 bits.
_MIN_JWT_KEY_BYTES = 32


def parse_duration(value: str) -> timedelta:
    """`"1d"`, `"12h"`, `"30m"`, `"45s"`, `"500ms"`; a bare number is seconds."""
    match = _DURATION.fullmatch(value.strip())
    if match is None:
        raise ValueError('must look like "1d", "12h", "30m" or a number of seconds')
    return int(match[1]) * _DURATION_UNITS[match[2] or "s"]


class Settings(BaseSettings):
    # Without hide_input_in_errors, a failed startup would print the secrets to the log.
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    DATABASE_URL: str

    # Base64; the decoded bytes are the key. api-gateway verifies tokens with the same value.
    JWT_SECRET: str
    JWT_EXPIRES_IN: str = "1h"

    # Expected in the `X-Internal-Key` header of `/internal/*` calls.
    INTERNAL_API_KEY: str

    # Level of this service's own loggers; libraries stay at INFO.
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("JWT_SECRET", "INTERNAL_API_KEY")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must be set")
        return value

    @field_validator("JWT_SECRET")
    @classmethod
    def _usable_signing_key(cls, value: str) -> str:
        try:
            key = base64.b64decode(value, validate=True)
        except binascii.Error as exc:
            raise ValueError("must be valid Base64") from exc
        if len(key) < _MIN_JWT_KEY_BYTES:
            raise ValueError(f"must decode to at least {_MIN_JWT_KEY_BYTES} bytes")
        return value

    @field_validator("JWT_EXPIRES_IN")
    @classmethod
    def _valid_duration(cls, value: str) -> str:
        parse_duration(value)
        return value

    @property
    def jwt_key(self) -> bytes:
        return base64.b64decode(self.JWT_SECRET)

    @property
    def jwt_lifetime(self) -> timedelta:
        return parse_duration(self.JWT_EXPIRES_IN)


@lru_cache
def get_settings() -> Settings:
    return Settings()
