# pipeline/wake_word.py
import queue
import numpy as np
from openwakeword.model import Model
from loguru import logger
from pathlib import Path

CHUNK_SAMPLES = 1280

def load_wake_word_model(config):
    project_root = Path(config["project_root"])
    model_path = project_root / config["wake_word"]["model_path"]
    if not model_path.exists():
        raise FileNotFoundError(f"Wake word model not found: {model_path}")
    logger.info(f"Loading wake word model from: {model_path}")
    model = Model(wakeword_models=[str(model_path)], inference_framework="onnx")
    logger.info("Wake word model loaded OK")
    return model

def listen_for_wake_word(config, oww_model, mic_queue):
    threshold = config["wake_word"]["vad_threshold"]
    mic_index = config["audio"]["mic_device_index"]
    logger.info(f"LISTENING -- mic device {mic_index}, threshold {threshold}")
    while True:
        try:
            mic_queue.get_nowait()
        except queue.Empty:
            break
    chunks = 0
    while True:
        try:
            chunk = mic_queue.get(timeout=1.0)
        except queue.Empty:
            continue
        chunks += 1
        scores = oww_model.predict(chunk)
        if chunks <= 10:
            continue
        for wakeword, score in scores.items():
            if score > threshold:
                logger.info(f"Wake word detected! model={wakeword} score={score:.3f}")
                return True