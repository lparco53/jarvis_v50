# tests/test_wake_word.py
# Say "Hey Jarvis" out loud to confirm wake word detection works.
# Press Ctrl+C to stop the test at any time.

import sys
sys.path.insert(0, "/home/lou/jarvis_v32")

from pipeline.config_loader import load_config
from pipeline.wake_word import load_wake_word_model, listen_for_wake_word

print("")
print("=== WAKE WORD TEST ===")
print("Loading config...")
config = load_config()

print("Loading wake word model (takes a few seconds)...")
model = load_wake_word_model(config)

print("")
print("Model ready. Say 'Hey Jarvis' clearly into the microphone.")
print("Press Ctrl+C to stop.")
print("")

try:
    result = listen_for_wake_word(config, model)
    if result:
        print("")
        print("=== WAKE WORD DETECTED -- TEST PASSED ===")
        print("")
except KeyboardInterrupt:
    print("")
    print("Test stopped by user (Ctrl+C).")
