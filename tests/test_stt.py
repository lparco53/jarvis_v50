# tests/test_stt.py
# Records your voice then transcribes it to text using Whisper on GPU.
# Confirms the full record --> transcribe path works.

import sys
sys.path.insert(0, "/home/lou/jarvis_v32")

from pipeline.config_loader import load_config
from pipeline.recorder import record_until_silence
from pipeline.stt import load_stt_model, transcribe

print("")
print("=== STT TEST ===")
config = load_config()

print("Loading Whisper model onto GPU (takes 20-30 seconds)...")
stt_model = load_stt_model(config)

print("")
print("Speak a sentence clearly into the microphone.")
print("Recording stops automatically when you stop speaking.")
print("")

audio = record_until_silence(config)

print("Transcribing...")
text = transcribe(audio, stt_model)

print("")
print(f"  You said: '{text}'")
print("")

if text:
    print("=== STT TEST PASSED ===")
else:
    print("=== STT TEST FAILED -- nothing transcribed ===")
print("")
