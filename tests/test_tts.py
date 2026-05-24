# tests/test_tts.py
import sys
sys.path.insert(0, "/home/lou/jarvis_v32")
from pipeline.config_loader import load_config
from pipeline.tts import load_tts_model, speak

print("")
print("=== TTS TEST ===")
config = load_config()
print("Loading Kokoro TTS model...")
tts_model = load_tts_model(config)
print("Speaking test sentence -- listen for audio from the speaker...")
speak("Hello Lou. I am Jarvis, your voice assistant. I am ready to help you today in Bancroft.", tts_model, config)
print("")
print("=== TTS TEST PASSED ===")
print("")
