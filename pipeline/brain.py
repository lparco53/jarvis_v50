# pipeline/brain.py
from openai import OpenAI
from loguru import logger
import os
import time

SYSTEM_PROMPT = (
    "You are Jarvis, a helpful and friendly voice assistant. "
    "You live on a Jetson Orin Nano in Bancroft, Ontario, Canada. "
    "Keep answers concise and conversational. Speak directly to the person. Never use their name. "
    "No bullet points or markdown. Speak naturally."
)

def load_brain(config):
    api_key = os.getenv("GROQ_API_KEY", "")
    model   = config["llm"]["model"]
    if not api_key:
        raise ValueError("GROQ_API_KEY missing from .env")
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    history = [{"role": "system", "content": SYSTEM_PROMPT}]
    logger.info(f"Brain loaded -- groq -- {model}")
    return client, history

def think(text, client, history, config):
    model        = config["llm"]["model"]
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
            logger.warning(f"Groq API attempt {attempt + 1}/3 failed: {e}")
            if attempt < 2:
                time.sleep(1)
    if not reply:
        logger.error("Groq API failed after 3 attempts")
        reply = "I am having trouble thinking right now. Please try again."
    history.append({"role": "assistant", "content": reply})
    if len(history) > memory_limit + 1:
        history[1:] = history[-(memory_limit):]
    logger.info(f"Reply: {reply[:80]!r}")
    return reply