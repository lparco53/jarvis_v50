# pipeline/tts.py
import io, subprocess, threading, time
import numpy as np
import sounddevice as sd
import soundfile as sf
import soxr
from openai import OpenAI
from loguru import logger
import os

PLAYBACK_RATE  = 44100
SPEAKER_DEVICE = None
PEAK_TARGET    = 0.85

def load_tts_model(config):
    api_key = os.getenv("GROQ_API_KEY", "")
    if not api_key:
        raise ValueError("GROQ_API_KEY missing from .env")
    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
    logger.info("Groq TTS client ready")
    return client

def speak(text, tts_client, config, stop_event=None):
    if not text:
        return
    fallback_cmd = config["tts"]["fallback_cmd"]
    logger.info(f"Speaking: '{text[:60]}'")
    try:
        response = tts_client.audio.speech.create(
            model="canopylabs/orpheus-v1-english",
            voice="troy",
            input=text,
            response_format="wav",
        )
        audio_bytes = io.BytesIO(response.content)
        samples, sample_rate = sf.read(audio_bytes, dtype="float32")
        if samples.ndim > 1:
            samples = samples[:, 0]
        if sample_rate != PLAYBACK_RATE:
            samples = soxr.resample(samples, sample_rate, PLAYBACK_RATE)
        peak = np.max(np.abs(samples))
        if peak > 0.001:
            samples = samples / peak * PEAK_TARGET
        stereo = np.stack([samples, samples], axis=1)
        play_done = threading.Event()
        def _play():
            sd.play(stereo, samplerate=PLAYBACK_RATE, device=SPEAKER_DEVICE)
            sd.wait()
            play_done.set()
        play_thread = threading.Thread(target=_play, daemon=True)
        play_thread.start()
        while not play_done.is_set():
            if stop_event and stop_event.is_set():
                sd.stop()
                logger.info("TTS interrupted")
                break
            time.sleep(0.05)
        play_thread.join(timeout=1.0)
        logger.info("TTS playback complete")
    except Exception as e:
        logger.warning(f"Groq TTS failed ({e}) -- using espeak-ng fallback")
        try:
            subprocess.run(fallback_cmd.split() + [text], check=True, timeout=30)
        except Exception as fe:
            logger.error(f"espeak-ng fallback also failed: {fe}")