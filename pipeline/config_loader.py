# pipeline/config_loader.py
# Loads config.yaml and .env and returns a single config dict.
# All other pipeline modules import from this one.

import os
import yaml
from pathlib import Path
from dotenv import load_dotenv
from loguru import logger

# Project root is the folder above pipeline/
PROJECT_ROOT = Path(__file__).parent.parent


def load_config():
    """Load config.yaml and .env, return merged config dict."""

    # --- Load .env (API keys) ---
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        logger.error(f".env not found at {env_path}")
        raise FileNotFoundError(f".env not found at {env_path}")
    load_dotenv(env_path)
    logger.info(f"Loaded .env from {env_path}")

    # --- Load config.yaml ---
    config_path = PROJECT_ROOT / "config.yaml"
    if not config_path.exists():
        logger.error(f"config.yaml not found at {config_path}")
        raise FileNotFoundError(f"config.yaml not found at {config_path}")
    with open(config_path, "r") as f:
        config = yaml.safe_load(f)
    logger.info(f"Loaded config.yaml from {config_path}")

    # --- Inject API key from environment ---
    config["llm"]["api_key"] = os.getenv("GROK_API_KEY", "")
    if not config["llm"]["api_key"]:
        logger.warning("GROK_API_KEY is missing from .env -- LLM will not work")

    # --- Store project root for other modules ---
    config["project_root"] = str(PROJECT_ROOT)

    return config
