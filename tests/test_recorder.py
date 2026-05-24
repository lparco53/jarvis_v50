# tests/test_recorder.py
# Speak into the mic -- recording stops when you go silent.
# Then it plays back what it recorded so you can confirm it worked.

import sys
sys.path.insert(0, "/home/lou/jarvis_v32")

import tempfile
import sounddevice as sd
import soundfile as sf

from pipeline.config_loader import load_config
from pipeline.recorder import record_until_silence

print("")
print("=== RECORDER TEST ===")
config = load_config()

print("")
print("Speak into the microphone now.")
print("Recording stops automatically when you stop speaking.")
print("")

audio = record_until_silence(config)

if len(audio) == 0:
    print("ERROR: No audio was captured. Check mic connection.")
    sys.exit(1)

sample_rate = config["audio"]["sample_rate"]
duration    = len(audio) / sample_rate
print(f"Captured {duration:.2f} seconds of audio")

# Save to a temp file so we can play it back
with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
    tmp_path = f.name
sf.write(tmp_path, audio, sample_rate)
print(f"Saved to: {tmp_path}")

# Play back the recording through the speaker
print("Playing back recording now...")
sd.play(audio, samplerate=sample_rate, device=config["audio"]["speaker_device_index"])
sd.wait()

print("")
print("=== RECORDER TEST PASSED ===")
print("")
