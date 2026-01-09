"""Configuration management for Orca."""

from pathlib import Path
from typing import Optional

import tomli
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class AnthropicConfig(BaseModel):
    api_key: str
    model: str = "claude-sonnet-4-20250514"


class DatabaseConfig(BaseModel):
    path: str = "orca.db"


class GmailConfig(BaseModel):
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    sender_email: str = ""
    app_password: str = ""
    recipient_email: str = ""
    enabled: bool = True


class IMessageConfig(BaseModel):
    recipient: str
    enabled: bool = True


class WorkerConfig(BaseModel):
    poll_interval: int = 5
    max_concurrent: int = 1


class OrcaConfig(BaseModel):
    anthropic: AnthropicConfig
    database: DatabaseConfig = DatabaseConfig()
    gmail: GmailConfig
    imessage: IMessageConfig
    worker: WorkerConfig = WorkerConfig()


_config: Optional[OrcaConfig] = None


def load_config(config_path: Optional[Path] = None) -> OrcaConfig:
    """Load configuration from TOML file."""
    global _config

    if _config is not None:
        return _config

    if config_path is None:
        # Installation directory (where this file lives)
        install_dir = Path(__file__).parent.parent

        # Look for config in standard locations
        candidates = [
            Path("config.toml"),  # Current directory
            install_dir / "config.toml",  # Installation directory
            Path.home() / ".config" / "orca" / "config.toml",
            Path("/etc/orca/config.toml"),
        ]
        for candidate in candidates:
            if candidate.exists():
                config_path = candidate
                break
        else:
            raise FileNotFoundError(
                "No config.toml found. Create one from config.example.toml"
            )

    with open(config_path, "rb") as f:
        data = tomli.load(f)

    _config = OrcaConfig(**data)
    return _config


def get_config() -> OrcaConfig:
    """Get the loaded configuration. Must call load_config first."""
    if _config is None:
        return load_config()
    return _config
