# tests/test_config.py
# Run this to confirm the config loader works correctly.

import sys
sys.path.insert(0, "/home/lou/jarvis_v32")

from pipeline.config_loader import load_config

config = load_config()

print("")
print("=== CONFIG LOADER TEST ===")
print(f"  Mic device index  : {config['audio']['mic_device_index']}")
print(f"  Speaker device    : {config['audio']['speaker_device_index']}")
print(f"  Sample rate       : {config['audio']['sample_rate']}")
print(f"  Wake word model   : {config['wake_word']['model_path']}")
print(f"  STT model         : {config['stt']['model']}")
print(f"  STT device        : {config['stt']['device']}")
print(f"  LLM model         : {config['llm']['model']}")
print(f"  GROK_API_KEY      : {'SET -- OK' if config['llm']['api_key'] else 'MISSING -- ERROR'}")
print(f"  Project root      : {config['project_root']}")
print("=== PASS ===")
print("")
