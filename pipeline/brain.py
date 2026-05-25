# pipeline/brain.py
from openai import OpenAI
from loguru import logger
import os
import time
import json
from pathlib import Path

SYSTEM_PROMPT = (
    "You are Jarvis, a helpful and friendly voice assistant. "
    "You live on a Jetson Orin Nano in Bancroft, Ontario, Canada. "
    "Keep answers concise and conversational. Speak directly to the person. Never use their name. "
    "No bullet points or markdown. Speak naturally."
)

PROVIDERS = {
    "groq": {
        "api_key_env": "GROQ_API_KEY",
        "base_url":    "https://api.groq.com/openai/v1",
        "model":       "llama-3.2-90b-vision-preview",
        "display":     "Groq Llama",
    },
    "grok": {
        "api_key_env": "GROK_API_KEY",
        "base_url":    "https://api.x.ai/v1",
        "model":       "grok-4.3",
        "display":     "xAI Grok",
    },
}

STATE_FILE = Path("/home/lou/jarvis_v32/data/llm_state.json")
_active_model = "grok-4.3"

def _load_saved_provider():
    if STATE_FILE.exists():
        try:
            data = json.loads(STATE_FILE.read_text())
            name = data.get("provider", "grok")
            if name in PROVIDERS:
                return name
        except Exception:
            pass
    return "grok"

def _save_provider(provider_name):
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps({"provider": provider_name}))
    except Exception as e:
        logger.warning(f"Could not save LLM state: {e}")

def _make_client(provider_name):
    p = PROVIDERS[provider_name]
    api_key = os.getenv(p["api_key_env"], "")
    if not api_key:
        raise ValueError(f"{p['api_key_env']} missing from .env")
    return OpenAI(api_key=api_key, base_url=p["base_url"])

def load_brain(config):
    global _active_model
    provider_name = _load_saved_provider()
    p = PROVIDERS[provider_name]
    client = _make_client(provider_name)
    _active_model = p["model"]
    history = [{"role": "system", "content": SYSTEM_PROMPT}]
    logger.info(f"Brain loaded -- {provider_name} -- {_active_model}")
    return client, history

def switch_provider(provider_name):
    global _active_model
    if provider_name not in PROVIDERS:
        logger.error(f"Unknown provider: {provider_name}")
        return None, None
    try:
        client = _make_client(provider_name)
        _active_model = PROVIDERS[provider_name]["model"]
        _save_provider(provider_name)
        display = PROVIDERS[provider_name]["display"]
        logger.info(f"Switched to {provider_name} -- {_active_model}")
        return client, display
    except Exception as e:
        logger.error(f"Failed to switch to {provider_name}: {e}")
        return None, None

def think(text, client, history, config):
    global _active_model
    model        = _active_model
    memory_limit = config["llm"]["memory_limit"]
    if not text:
        return "I did not catch that. Could you please repeat?"
    logger.info(f"Thinking: {text!r}")
    history.append({"role": "user", "content": text})
    reply = None
    for attempt in range(3):
        try:
            response = client.chat.completions.create(
                model=model, messages=history,
                max_tokens=80, temperature=0.7,
            )
            reply = response.choices[0].message.content.strip()
            break
        except Exception as e:
            logger.warning(f"API attempt {attempt + 1}/3 failed: {e}")
            if attempt < 2:
                time.sleep(1)
    if not reply:
        logger.error("API failed after 3 attempts")
        reply = "I am having trouble thinking right now. Please try again."
    history.append({"role": "assistant", "content": reply})
    if len(history) > memory_limit + 1:
        history[1:] = history[-(memory_limit):]
    logger.info(f"Reply: {reply[:80]!r}")
    return reply