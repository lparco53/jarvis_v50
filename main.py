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
from pipeline.brain import load_brain, think, switch_provider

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
        logger.warning("No internet connection -- API will not work")
        return False


def ensure_audio_routing():
    """Self-healing audio check - ensures ReSpeaker is the default PulseAudio sink."""
    import subprocess
    try:
        result = subprocess.run(['pactl', 'info'], capture_output=True, text=True, timeout=5)
        default_sink = ""
        for line in result.stdout.split('\n'):
            if 'Default Sink:' in line:
                default_sink = line.split(':', 1)[1].strip()
                break
        
        if 'reSpeaker' in default_sink or 'Seeed' in default_sink:
            logger.info(f"Audio routing OK: {default_sink}")
            return
        
        logger.warning(f"Audio routing broken (current: {default_sink}) - fixing...")
        result = subprocess.run(['pactl', 'list', 'sinks', 'short'], capture_output=True, text=True, timeout=5)
        for line in result.stdout.split('\n'):
            if 'reSpeaker' in line or 'Seeed' in line:
                parts = line.split()
                if len(parts) >= 2:
                    sink_name = parts[1]
                    subprocess.run(['pactl', 'set-default-sink', sink_name], timeout=5)
                    logger.info(f"Audio routing fixed: {sink_name}")
                    return
        
        logger.warning("Could not find ReSpeaker sink to set as default")
    except Exception as e:
        logger.warning(f"Audio routing check failed: {e}")


def beep(config):
    rate = config["audio"]["sample_rate"]
    t    = np.linspace(0, 0.15, int(rate * 0.15), False)
    tone = (np.sin(2 * np.pi * 880 * t) * 0.3).astype(np.float32)
    sd.play(tone, samplerate=rate, device=config["audio"]["speaker_device_index"])
    sd.wait()


def flush_wake_word_model(oww_model):
    silent = np.zeros(1280, dtype=np.int16)
    for _ in range(35):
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
    ensure_audio_routing()
    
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
            
            text_lower = text.lower()
            logger.info(f"[DEBUG] Checking switch: text_lower={text_lower!r}")
            
            # Explicit boolean test for debugging
            test_grok = "switch to grok" in text_lower
            test_xai = "switch to xai" in text_lower
            test_llama = "switch to llama" in text_lower
            test_groq = "switch to groq" in text_lower
            logger.info(f"[DEBUG] Boolean tests: grok={test_grok}, xai={test_xai}, llama={test_llama}, groq={test_groq}")
            
            # Fuzzy matching for common STT misspellings
            if any(x in text_lower for x in ["switch to grok", "switch to gruck", "switch to grog", "switch to grock", "switch to xai"]):
                logger.info("[DEBUG] Matched 'switch to grok' or 'switch to xai'")
                new_client, display = switch_provider("grok")
                if new_client:
                    client = new_client
                    speak(f"Switched to {display}.", tts_model, config)
                else:
                    speak("I could not switch to Grok. Please check your xAI API key.", tts_model, config)
                continue
            elif any(x in text_lower for x in ["switch to llama", "switch to lamma", "switch to lemma", "switch to groq", "switch to grok"]):
                logger.info("[DEBUG] Matched 'switch to llama' or 'switch to groq'")
                new_client, display = switch_provider("groq")
                if new_client:
                    client = new_client
                    speak(f"Switched to {display}.", tts_model, config)
                else:
                    speak("I could not switch to Llama. Please check your Groq API key.", tts_model, config)
                continue
            
            logger.info("[DEBUG] No switch command detected, proceeding to think()")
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