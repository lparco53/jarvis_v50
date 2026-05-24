# tests/test_brain.py
import sys
sys.path.insert(0, "/home/lou/jarvis_v32")
from pipeline.config_loader import load_config
from pipeline.brain import load_brain, think

print("")
print("=== BRAIN TEST ===")
config = load_config()

print("Connecting to Grok API...")
client, history = load_brain(config)

print("Sending question 1...")
reply1 = think("Hello Jarvis, what is today\'s date and where are you located?", client, history, config)
print(f"  Reply 1: {reply1}")
print("")

print("Sending question 2...")
reply2 = think("What is the weather usually like in Bancroft in May?", client, history, config)
print(f"  Reply 2: {reply2}")
print("")

if reply1 and reply2:
    print("=== BRAIN TEST PASSED ===")
else:
    print("=== BRAIN TEST FAILED ===")
print("")
