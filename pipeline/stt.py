# pipeline/stt.py
# Transcribes recorded audio to text using faster-whisper on CUDA GPU.

from faster_whisper import WhisperModel
from loguru import logger


def load_stt_model(config):
    """Load the faster-whisper model onto the GPU. Returns the model object."""
    model_size   = config["stt"]["model"]
    device       = config["stt"]["device"]
    compute_type = config["stt"]["compute_type"]

    logger.info(f"Loading STT model: {model_size} on {device} ({compute_type})")
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    logger.info("STT model loaded OK")
    return model


def transcribe(audio, stt_model):
    """
    Transcribe a numpy float32 audio array to text.
    Returns the transcribed text as a string, or empty string if nothing heard.
    """
    if len(audio) == 0:
        logger.warning("transcribe() called with empty audio -- returning empty string")
        return ""

    logger.info("Transcribing audio...")

    segments, info = stt_model.transcribe(
        audio,
        beam_size=5,
        language="en",
        vad_filter=True,         # skip silent parts automatically
        vad_parameters=dict(min_silence_duration_ms=500),
    )

    # Collect all segment text into one string
    text = " ".join(segment.text.strip() for segment in segments).strip()

    if text:
        logger.info(f"Transcribed: '{text}'")
    else:
        logger.warning("Transcription returned empty -- nothing was understood")

    return text
