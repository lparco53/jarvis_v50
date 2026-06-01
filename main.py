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

COOLDOWN_SECONDS = 0.5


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


def discover_audio_devices():
    """Find mic and speaker by name, not by device number.
    Works after reboot regardless of USB enumeration order.
    Priority: ReSpeaker > Brio (mic), ReSpeaker > Jieli (speaker)"""
    import subprocess
    mic_names = ["respeaker", "xvf3800", "seeed", "brio"]
    spk_names = ["respeaker", "xvf3800", "seeed", "jieli", "composite"]
    pulse_spk_names = ["reSpeaker", "Seeed", "Jieli"]
    # Find mic and speaker in sounddevice
    mic_idx = None
    mic_channels = 1
    mic_found = "none"
    spk_idx = None
    for i, d in enumerate(sd.query_devices()):
        name_lower = d["name"].lower()
        if mic_idx is None and d["max_input_channels"] > 0:
            for mn in mic_names:
                if mn in name_lower:
                    mic_idx = i
                    mic_channels = min(d["max_input_channels"], 2)
                    mic_found = d["name"]
                    if "respeaker" in name_lower or "xvf3800" in name_lower:
                        mic_channels = 2
                    break
        if spk_idx is None and d["max_output_channels"] > 0:
            for sn in spk_names:
                if sn in name_lower:
                    spk_idx = i
                    break
    if mic_idx is not None:
        logger.info(f"Mic found: device {mic_idx} = {mic_found} ({mic_channels}ch)")
    else:
        logger.error("No known microphone found!")
    # Set PulseAudio default sink and source
    try:
        result = subprocess.run(["pactl", "list", "sinks", "short"],
                                capture_output=True, text=True, timeout=5)
        for line in result.stdout.split("\n"):
            for pn in pulse_spk_names:
                if pn in line:
                    sink_name = line.split()[1]
                    subprocess.run(["pactl", "set-default-sink", sink_name], timeout=5)
                    logger.info(f"PulseAudio sink: {sink_name}")
                    break
        result = subprocess.run(["pactl", "list", "sources", "short"],
                                capture_output=True, text=True, timeout=5)
        for line in result.stdout.split("\n"):
            for mn in ["reSpeaker", "Seeed", "Brio"]:
                if mn in line and "monitor" not in line:
                    src_name = line.split()[1]
                    subprocess.run(["pactl", "set-default-source", src_name], timeout=5)
                    logger.info(f"PulseAudio source: {src_name}")
                    break
    except Exception as e:
        logger.warning(f"PulseAudio setup: {e}")
    return mic_idx, mic_channels


def beep(config):
    rate = config["audio"]["sample_rate"]
    t    = np.linspace(0, 0.15, int(rate * 0.15), False)
    tone = (np.sin(2 * np.pi * 880 * t) * 0.3).astype(np.float32)
    sd.play(tone, samplerate=rate, device=None)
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
    mic_idx, mic_channels = discover_audio_devices()

    config       = load_config()
    config['audio']['mic_device_index'] = mic_idx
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

    def wait_for_wake_word():
        """Simple blocking wake word detection.
        Creates a fresh model each time for guaranteed clean state.
        No background thread needed -- simple and reliable."""
        nonlocal oww_model
        logger.info("Loading fresh wake word model...")
        oww_model = load_wake_word_model(config)
        # Drain any stale audio from queue
        drained = 0
        while True:
            try:
                oww_queue.get_nowait()
                drained += 1
            except q_mod.Empty:
                break
        if drained > 0:
            logger.info(f"Drained {drained} stale chunks from queue")
        # Warmup: feed real audio but ignore scores
        logger.info("Warming up wake word model...")
        for i in range(10):
            try:
                chunk = oww_queue.get(timeout=0.5)
                oww_model.predict(chunk)
            except q_mod.Empty:
                continue
        logger.info("LISTENING for wake word...")
        while True:
            try:
                chunk = oww_queue.get(timeout=1.0)
            except q_mod.Empty:
                continue
            scores = oww_model.predict(chunk)
            for wakeword, score in scores.items():
                if score > threshold:
                    logger.info(f"Wake word detected! model={wakeword} score={score:.3f}")
                    return True

    mic_stream = sd.InputStream(
        device=config["audio"]["mic_device_index"],
        samplerate=config["audio"]["sample_rate"],
        channels=mic_channels, dtype="float32", blocksize=1280,
        latency="high",
        callback=mic_callback
    )
    mic_stream.start()
    logger.info("Mic stream open -- stays open entire session")

    speak("Jarvis is ready.", tts_model, config)
    logger.info("=== JARVIS V32 READY ===")

    while True:
        try:
            logger.info("STATE: LISTENING")
            pipeline_busy.clear()
            wait_for_wake_word()       # block until wake word detected

            # Enter CONVERSATION MODE -- no wake word needed until silence
            conversation_active = True
            empty_count = 0
            first_question = True
            while conversation_active:
                logger.info("STATE: RECORDING")
                pipeline_busy.set()
                if first_question:
                    beep(config)
                    first_question = False

                # In conversation mode, use longer silence timeout
                conv_config = dict(config)
                conv_config["recorder"] = dict(config["recorder"])
                if empty_count == 0:
                    conv_config["recorder"]["silence_duration"] = 1.0
                else:
                    conv_config["recorder"]["silence_duration"] = 5.0

                audio = record_until_silence(conv_config, record_queue)
                pipeline_busy.clear()

                if len(audio) == 0:
                    logger.info("No audio -- exiting conversation")
                    conversation_active = False
                    break

                pipeline_busy.set()
                logger.info("STATE: THINKING")
                text = transcribe(audio, stt_model)

                if not text.strip():
                    empty_count += 1
                    if empty_count >= 2:
                        logger.info("Silence -- exiting conversation")
                        conversation_active = False
                        pipeline_busy.clear()
                        break
                    logger.warning("Nothing transcribed -- listening again")
                    pipeline_busy.clear()
                    continue

                empty_count = 0
                text_lower = text.lower()
                logger.info(f"Transcribed: {text!r}")

                # Check for exit phrases
                if any(x in text_lower for x in ["goodbye", "go to sleep", "that's all", "thats all", "never mind", "stop"]):
                    speak("Going back to sleep.", tts_model, config)
                    conversation_active = False
                    pipeline_busy.clear()
                    break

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
                logger.info("STATE: CONVERSATION -- ready for next question")
                time.sleep(0.3)
                pipeline_busy.clear()

        except KeyboardInterrupt:
            logger.info("Shutdown requested")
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
