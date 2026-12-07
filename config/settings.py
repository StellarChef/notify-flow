"""Single source of configuration for the whole project.

Every environment variable the app reads is declared here, grouped by the part
of the system that uses it. Modules import `settings` and read e.g.
`settings.db.url` - nobody else calls os.getenv or load_dotenv.

All groups are validated once, when this module is first imported (at startup).
A missing or malformed value stops the app with one error listing every problem
(variable names only, never values), instead of surfacing later as a 500 on
somebody's request.

Secrets are SecretStr: they print as '**********' in logs, tracebacks and
reprs. Call .get_secret_value() only at the point where the raw value is used.
"""

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Absolute path, so it works whatever the working directory is. In Docker the
# file is not copied in (.dockerignore) - compose passes the same values through
# env_file, and real environment variables always win over the file.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class _Group(BaseSettings):
    # extra="ignore": .env also holds variables for other groups and for
    # docker-compose (DB_HOST, DB_PORT...), which this group does not declare.
    # hide_input_in_errors: never echo a (possibly secret) value in an error.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True
    )


class DatabaseSettings(_Group):
    model_config = SettingsConfigDict(env_prefix="DB_")

    # DB_URL. SecretStr because the connection string carries the password.
    url: SecretStr


class AuthSettings(_Group):
    # SECRET_KEY. Signs the JWTs - a short or empty key makes tokens forgeable.
    secret_key: SecretStr = Field(min_length=32)
    # ACCESS_TOKEN_EXPIRE_MINUTES
    access_token_expire_minutes: int = Field(default=15, gt=0)
    algorithm: str = "HS256"


class WebhookSettings(_Group):
    model_config = SettingsConfigDict(env_prefix="WEBHOOK_")

    # WEBHOOK_SECRET. Required: without it every webhook call would crash
    # compare_digest instead of being rejected cleanly.
    secret: SecretStr = Field(min_length=1)


class ShoperSettings(_Group):
    model_config = SettingsConfigDict(env_prefix="SHOPER_")

    # SHOPER_API_KEY
    api_key: SecretStr
    # SHOPER_CLIENT_ID - not used by the code yet, so optional.
    client_id: str | None = None
    # SHOP_ADDRESS - no SHOPER_ prefix in .env, hence the explicit alias.
    shop_address: str = Field(validation_alias="SHOP_ADDRESS")


class LoggingSettings(_Group):
    model_config = SettingsConfigDict(env_prefix="LOG_")

    # LOG_LEVEL
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @field_validator("level", mode="before")
    @classmethod
    def _upper(cls, value: str) -> str:
        # Accept "debug" from .env the same as "DEBUG".
        return value.upper() if isinstance(value, str) else value


def _env_name(group: type[_Group], field: str) -> str:
    # Aliases (SHOP_ADDRESS) are already the variable name; others get the prefix.
    if field.isupper():
        return field
    return (group.model_config.get("env_prefix", "") + field).upper()


def _load(group: type[_Group], problems: list[str]):
    try:
        return group()
    except ValidationError as exc:
        for err in exc.errors():
            # Built by hand, without err["input"]: the input may be a secret.
            problems.append(f"  {_env_name(group, str(err['loc'][0]))}: {err['msg']}")
        return None


class Settings:
    """All groups, loaded together so one startup error lists every problem."""

    def __init__(self) -> None:
        problems: list[str] = []
        self.db: DatabaseSettings = _load(DatabaseSettings, problems)
        self.auth: AuthSettings = _load(AuthSettings, problems)
        self.webhook: WebhookSettings = _load(WebhookSettings, problems)
        self.shoper: ShoperSettings = _load(ShoperSettings, problems)
        self.logging: LoggingSettings = _load(LoggingSettings, problems)
        if problems:
            raise RuntimeError(
                "Invalid configuration - fix these in .env (see .env.example):\n"
                + "\n".join(problems)
            )


settings = Settings()
