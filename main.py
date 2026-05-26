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
from pipeline.wake_word import load_wake_word_model
from pipeline.recorder import record_until_silence
from pipeline.stt import load_stt_model, transcribe
from pipeline.tts import load_tts_model, speak
from pipeline.brain import load_brain, think, switch_provider

COOLDOWN_SECONDS = 1.5


def check_system_health():
    try:
        with open("/proc/meminfo") as f:
            lines = f.readlines()
        mem = {}
        for line in lines:
            parts = line.split()
            if len(parts) >= 2:
                mem[parts[0].rstrip(":")] = int(parts[1])
        available_gb = mem.get("MemAvailable", 0) / (1024 ** 2)
        if available_gb < 1.0:
            logger.warning(f"LOW RAM WARNING: only {available_gb:.1f}GB available")
        else:
            logger.info(f"RAM OK: {available_gb:.1f}GB available")
    except Exception as e:
        logger.warning(f"Could not check RAM: {e}")
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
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
    import subprocess
    try:
        result = subprocess.run(["pactl", "info"], capture_output=True, text=True, timeout=5)
        default_sink = ""
        for line in result.stdout.split("\n"):
            if "Default Sink:" in line:
                default_sink = line.split(":", 1)[1].strip()
                break
        if "reSpeaker" in default_sink or "Seeed" in default_sink:
            logger.info(f"Audio routing OK: {default_sink}")
            return
        logger.warning(f"Audio routing broken (current: {default_sink}) - fixing...")
        result = subprocess.run(["pactl", "list", "sinks", "short"], capture_output=True, text=True, timeout=5)
        for line in result.stdout.split("\n"):
            if "reSpeaker" in line or "Seeed" in line:
                parts = line.split()
                if len(parts) >= 2:
                    sink_name = parts[1]
                    subprocess.run(["pactl", "set-default-sink", sink_name], timeout=5)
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

    config       = load_config()
    oww_model    = load_wake_word_model(config)
    stt_model    = load_stt_model(config)
    warmup_stt(stt_model)
    tts_model    = load_tts_model(config)
    client, history = load_brain(config)

    threshold = config["wake_word"]["threshold"]

    # Two queues: OWW always receives audio; record queue only during recording
    oww_queue    = q_mod.Queue(maxsize=50)
    record_queue = q_mod.Queue(maxsize=200)

    # Threading events
    wake_event     = threading.Event()   # set when wake word detected
    pipeline_busy  = threading.Event()   # set during recording/STT/TTS
    oww_stop       = threading.Event()   # set to stop OWW thread on exit

    def mic_callback(indata, frames, time_info, status):
        chunk = (indata[:, 0] * 32767).astype(np.int16)
        # Always feed OWW queue
        try:
            oww_queue.put_nowait(chunk.copy())
        except q_mod.Full:
            try:
                oww_queue.get_nowait()
            except q_mod.Empty:
                pass
            try:
                oww_queue.put_nowait(chunk.copy())
            except q_mod.Full:
                pass
        # Feed recorder only when pipeline is busy recording
        if pipeline_busy.is_set():
            try:
                record_queue.put_nowait(chunk.copy())
            except q_mod.Full:
                try:
                    record_queue.get_nowait()
                except q_mod.Empty:
                    pass
                try:
                    record_queue.put_nowait(chunk.copy())
                except q_mod.Full:
                    pass

    def oww_worker():
        """Background thread: continuously feeds audio to OWW model."""
        chunk_count = 0
        logger.info("OWW thread started")
        while not oww_stop.is_set():
            try:
                chunk = oww_queue.get(timeout=0.1)
            except q_mod.Empty:
                continue
            chunk_count += 1
            scores = oww_model.predict(chunk)
            # Only detect when pipeline is free and past warm-up
            if not pipeline_busy.is_set() and chunk_count > 10:
                for wakeword, score in scores.items():
                    if score > threshold and not wake_event.is_set():
                        logger.info(f"Wake word detected! model={wakeword} score={score:.3f}")
                        wake_event.set()
                        chunk_count = 0
        logger.info("OWW thread stopped")

    oww_thread = threading.Thread(target=oww_worker, daemon=True)

    mic_stream = sd.InputStream(
        device=config["audio"]["mic_device_index"],
        samplerate=config["audio"]["sample_rate"],
        channels=2, dtype="float32", blocksize=1280,
        latency="high",
        callback=mic_callback
    )
    mic_stream.start()
    logger.info("Mic stream open -- stays open entire session")
    oww_thread.start()

    speak("Jarvis is ready.", tts_model, config)
    logger.info("=== JARVIS V32 READY ===")

    while True:
        try:
            logger.info("STATE: LISTENING")
            wake_event.clear()
            pipeline_busy.clear()
            wake_event.wait()          # block until OWW thread detects wake word

            logger.info("STATE: RECORDING")
            pipeline_busy.set()        # stop OWW detection, start recording queue
            beep(config)
            audio = record_until_silence(config, record_queue)
            pipeline_busy.clear()

            if len(audio) == 0:
                logger.warning("No audio -- returning to LISTENING")
                continue

            pipeline_busy.set()        # keep busy during STT/think/speak
            logger.info("STATE: THINKING")
            text = transcribe(audio, stt_model)
            if not text.strip():
                logger.warning("Nothing transcribed -- returning to LISTENING")
                speak("I did not catch that.", tts_model, config)
                pipeline_busy.clear()
                continue

            text_lower = text.lower()
            logger.info(f"Transcribed: {text!r}")

            if any(x in text_lower for x in ["switch to grok", "switch to gruck", "switch to grog", "switch to grock", "switch to xai"]):
                new_client, display = switch_provider("grok")
                if new_client:
                    client = new_client
                    speak(f"Switched to {display}.", tts_model, config)
                else:
                    speak("I could not switch to Grok. Please check your xAI API key.", tts_model, config)
                pipeline_busy.clear()
                continue
            elif any(x in text_lower for x in ["switch to llama", "switch to lamma", "switch to lemma", "switch to groq"]):
                new_client, display = switch_provider("groq")
                if new_client:
                    client = new_client
                    speak(f"Switched to {display}.", tts_model, config)
                else:
                    speak("I could not switch to Llama. Please check your Groq API key.", tts_model, config)
                pipeline_busy.clear()
                continue

            reply = think(text, client, history, config)
            logger.info("STATE: SPEAKING")
            stop_event = threading.Event()
            speak(reply, tts_model, config, stop_event=stop_event)
            logger.info("STATE: COOLDOWN")
            time.sleep(COOLDOWN_SECONDS)
            pipeline_busy.clear()

        except KeyboardInterrupt:
            logger.info("Shutdown requested")
            oww_stop.set()
            speak("Goodbye Lou.", tts_model, config)
            break
        except Exception as e:
            logger.error(f"Pipeline error: {e}")
            pipeline_busy.clear()
            time.sleep(2)
            continue

    mic_stream.stop()
    mic_stream.close()
    logger.info("=== JARVIS V32 STOPPED ===")


if __name__ == "__main__":
    main()
