# pipeline/brain.py
import os
from datetime import datetime
import json
from pathlib import Path
from groq import Groq
from loguru import logger

STATE_FILE = Path.home() / "jarvis_v32" / "data" / "llm_state.json"

PROVIDERS = {
    "grok": {
        "client_class": Groq,
        "api_key_env": "GROK_API_KEY",
        "base_url": "https://api.x.ai/v1",
        "model": "grok-4.3",
        "display_name": "xAI Grok"
    },
    "groq": {
        "client_class": Groq,
        "api_key_env": "GROQ_API_KEY",
        "base_url": "https://api.groq.com",
        "model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "display_name": "Groq Llama 4 Scout"
    }
}

def load_state():
    """Load the last used provider from state file."""
    if STATE_FILE.exists():
        try:
            with open(STATE_FILE, 'r') as f:
                state = json.load(f)
                provider = state.get("provider", "grok")
                if provider in PROVIDERS:
                    return provider
        except Exception as e:
            logger.warning(f"Could not load LLM state: {e}")
    return "grok"  # Default to grok

def save_state(provider):
    """Save the current provider to state file."""
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(STATE_FILE, 'w') as f:
            json.dump({"provider": provider}, f)
    except Exception as e:
        logger.warning(f"Could not save LLM state: {e}")

def switch_provider(provider_name):
    """Switch to a different LLM provider."""
    if provider_name not in PROVIDERS:
        logger.error(f"Unknown provider: {provider_name}")
        return None, None
    
    config = PROVIDERS[provider_name]
    api_key = os.getenv(config["api_key_env"])
    if not api_key:
        logger.error(f"Missing API key: {config['api_key_env']}")
        return None, None
    
    client = config["client_class"](api_key=api_key, base_url=config["base_url"])
    save_state(provider_name)
    logger.info(f"Switched to {provider_name} -- {config['model']}")
    return client, config["display_name"]

def load_brain(config):
    """Initialize the LLM client with the last used provider."""
    provider_name = load_state()
    provider_config = PROVIDERS[provider_name]
    
    api_key = os.getenv(provider_config["api_key_env"])
    if not api_key:
        raise ValueError(f"Missing API key: {provider_config['api_key_env']}")
    
    client = provider_config["client_class"](api_key=api_key, base_url=provider_config["base_url"])
    history = []
    
    logger.info(f"Brain loaded -- {provider_name} -- {provider_config['model']}")
    return client, history

def think(user_input, client, history, config):
    """Send input to LLM and return response."""
    logger.info(f"Thinking: {user_input!r}")
    
    # Determine which provider we're using based on client base_url
    provider_name = "grok"
    for name, pconfig in PROVIDERS.items():
        if client.base_url == pconfig["base_url"]:
            provider_name = name
            break
    
    model = PROVIDERS[provider_name]["model"]
    
    history.append({"role": "user", "content": user_input})
    
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": f"You are Jarvis, a helpful voice assistant running on a Jetson Orin Nano in {config['llm']['location']}. Keep responses concise and conversational. Current time: " + datetime.now().strftime("%A %B %d, %Y at %I:%M %p") + "."},
                    *history[-config["llm"]["memory_limit"]:]
                ]
            )
            reply = response.choices[0].message.content
            history.append({"role": "assistant", "content": reply})
            logger.info(f"Reply: {reply!r}")
            return reply
        except Exception as e:
            logger.warning(f"API attempt {attempt + 1}/3 failed: {e}")
            if attempt == 2:
                logger.error("API failed after 3 attempts")
                return "I am having trouble thinking right now. Please try again."