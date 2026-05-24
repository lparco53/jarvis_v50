# pipeline/recorder.py
import numpy as np
import queue
from loguru import logger

MIN_RECORD_SECONDS = 2.0
MAX_RECORD_SECONDS = 10.0
SILENCE_THRESHOLD  = 0.03
SILENCE_DURATION   = 1.2
CHUNK_SAMPLES      = 1280  # matches persistent mic stream blocksize in main.py

def record_until_silence(config, mic_queue):
    sample_rate    = config["audio"]["sample_rate"]
    mic_index      = config["audio"]["mic_device_index"]
    min_chunks     = int((MIN_RECORD_SECONDS * sample_rate) / CHUNK_SAMPLES)
    max_chunks     = int((MAX_RECORD_SECONDS * sample_rate) / CHUNK_SAMPLES)
    silence_chunks = int((SILENCE_DURATION   * sample_rate) / CHUNK_SAMPLES)
    logger.info(f"RECORDING -- mic device {mic_index}")
    while True:
        try:
            mic_queue.get_nowait()
        except queue.Empty:
            break
    recorded_chunks    = []
    silent_chunk_count = 0
    while True:
        try:
            chunk_int16 = mic_queue.get(timeout=1.0)
        except queue.Empty:
            logger.warning("Mic queue timeout during recording")
            break
        chunk = chunk_int16.astype(np.float32) / 32767.0
        recorded_chunks.append(chunk)
        rms = np.sqrt(np.mean(chunk ** 2))
        if rms < SILENCE_THRESHOLD:
            silent_chunk_count += 1
        else:
            silent_chunk_count = 0
        num_chunks = len(recorded_chunks)
        if num_chunks < min_chunks:
            continue
        if silent_chunk_count >= silence_chunks:
            logger.info(f"Silence detected -- stopping ({num_chunks} chunks)")
            break
        if num_chunks >= max_chunks:
            logger.warning("Maximum recording time reached -- stopping")
            break
    if not recorded_chunks:
        logger.warning("No audio was recorded")
        return np.array([], dtype=np.float32)
    audio    = np.concatenate(recorded_chunks, axis=0)
    duration = len(audio) / sample_rate
    logger.info(f"Recorded {duration:.2f} seconds ({len(audio)} samples)")
    return audio