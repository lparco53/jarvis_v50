#!/usr/bin/env python3
import sys, time, threading
import queue as q_mod
import numpy as np
sys.path.insert(0, "/home/lou/jarvis_v32")
import sounddevice as sd
from loguru import logger

logger.add(
    "/home/lou/jarvis_v32/logs/jarvis_{time:YYYY-MM-DD}.log",
    rotation="10 MB",
    retention="7 days",
    level="INFO",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} - {message}"
)

from pipeline.config_loader import load_config
from pipeline.wake_word import load_wake_word_model, listen_for_wake_word
from pipeline.recorder import record_until_silence
from pipeline.stt import load_stt_model, transcribe
from pipeline.tts import load_tts_model, speak
from pipeline.brain import load_brain, think

COOLDOWN_SECONDS = 1.5


def check_system_health():
    try:
        with open('/proc/meminfo') as f:
            lines = f.readlines()
        mem = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                mem[parts[0].rstrip(':')] = int(parts[1])
        available_gb = mem.get('MemAvailable', 0) / (1024 ** 2)
        if available_gb < 1.0:
            logger.warning(f"LOW RAM WARNING: only {available_gb:.1f}GB available")
        else:
            logger.info(f"RAM OK: {available_gb:.1f}GB available")
    except Exception as e:
        logger.warning(f"Could not check RAM: {e}")
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            temp_c = int(f.read().strip()) / 1000
        if temp_c > 75:
            logger.warning(f"HIGH TEMPERATURE WARNING: {temp_c:.1f}C")
        else:
            logger.info(f"Temperature OK: {temp_c:.1f}C")
    except Exception as e:
        logger.warning(f"Could not check temperature: {e}")


def check_network():
    import socket
    try:
        socket.setdefaulttimeout(3)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect(("8.8.8.8", 53))
        logger.info("Network connectivity confirmed")
        return True
    except socket.error:
        logger.warning("No internet connection -- Groq API will not work")
        return False


def beep(config):
    rate = config["audio"]["sample_rate"]
    t    = np.linspace(0, 0.15, int(rate * 0.15), False)
    tone = (np.sin(2 * np.pi * 880 * t) * 0.3).astype(np.float32)
    sd.play(tone, samplerate=rate, device=config["audio"]["speaker_device_index"])
    sd.wait()


def flush_wake_word_model(oww_model):
    silent = np.zeros(1280, dtype=np.int16)
    for _ in range(30):
        oww_model.predict(silent)


def warmup_stt(stt_model):
    import gc
    import torch
    logger.info("Warming up STT model...")
    silent = np.zeros(16000, dtype=np.float32)
    for attempt in range(3):
        try:
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
            segments, _ = stt_model.transcribe(silent, beam_size=1, language="en")
            for _ in segments:
                pass
            logger.info("STT warmup complete")
            return
        except Exception as e:
            logger.warning(f"STT warmup attempt {attempt + 1}/3 failed: {e}")
            time.sleep(1)
    logger.warning("STT warmup failed after 3 attempts (non-fatal)")


def main():
    logger.info("=== JARVIS V32 STARTING ===")
    check_system_health()
    check_network()
    config    = load_config()
    oww_model = load_wake_word_model(config)
    stt_model = load_stt_model(config)
    warmup_stt(stt_model)
    tts_model = load_tts_model(config)
    client, history = load_brain(config)

    mic_queue = q_mod.Queue(maxsize=200)

    def mic_callback(indata, frames, time_info, status):
        chunk = (indata[:, 0] * 32767).astype(np.int16)
        try:
            mic_queue.put_nowait(chunk.copy())
        except q_mod.Full:
            try:
                mic_queue.get_nowait()
            except q_mod.Empty:
                pass
            try:
                mic_queue.put_nowait(chunk.copy())
            except q_mod.Full:
                pass

    mic_stream = sd.InputStream(
        device=config["audio"]["mic_device_index"],
        samplerate=config["audio"]["sample_rate"],
        channels=1, dtype="float32", blocksize=1280,
        latency='high',
        callback=mic_callback
    )
    mic_stream.start()
    logger.info("Mic stream open -- stays open entire session")

    speak("Jarvis is ready.", tts_model, config)
    logger.info("=== JARVIS V32 READY ===")

    while True:
        try:
            logger.info("STATE: LISTENING")
            listen_for_wake_word(config, oww_model, mic_queue)
            logger.info("STATE: RECORDING")
            beep(config)
            audio = record_until_silence(config, mic_queue)
            if len(audio) == 0:
                logger.warning("No audio -- returning to LISTENING")
                continue
            logger.info("STATE: THINKING")
            text = transcribe(audio, stt_model)
            if not text.strip():
                logger.warning("Nothing transcribed -- returning to LISTENING")
                speak("I did not catch that.", tts_model, config)
                continue
            reply = think(text, client, history, config)
            logger.info("STATE: SPEAKING")
            flush_wake_word_model(oww_model)
            stop_event = threading.Event()
            speak(reply, tts_model, config, stop_event=stop_event)
            flush_wake_word_model(oww_model)
            logger.info("STATE: COOLDOWN")
            time.sleep(COOLDOWN_SECONDS)
        except KeyboardInterrupt:
            logger.info("Shutdown requested")
            speak("Goodbye Lou.", tts_model, config)
            break
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            time.sleep(2)
            continue

    mic_stream.stop()
    mic_stream.close()
    logger.info("=== JARVIS V32 STOPPED ===")


if __name__ == "__main__":
    main()