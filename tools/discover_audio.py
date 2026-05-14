"""
Discovers ALSA audio device indices and writes them to config.yaml.
Run at every boot before starting the pipeline.
"""
import sounddevice as sd
import yaml
import os

CONFIG_PATH = os.path.expanduser("~/jarvis_v32/config.yaml")
MIC_KEYWORDS = ["xvf", "respeaker", "seeed", "usb"]
SPK_KEYWORDS = ["respeaker", "3.5", "headphone", "analog", "jieli"]

def find_device(keywords, kind):
    devices = sd.query_devices()
    for i, d in enumerate(devices):
        name = d["name"].lower()
        if kind == "input" and d["max_input_channels"] < 1: continue
        if kind == "output" and d["max_output_channels"] < 1: continue
        if any(k in name for k in keywords):
            return i, d["name"]
    return None, None

mic_idx, mic_name = find_device(MIC_KEYWORDS, "input")
spk_idx, spk_name = find_device(SPK_KEYWORDS, "output")

if mic_idx is None:
    print("WARNING: XVF3800 mic not found. Check USB 3.0 port.")
if spk_idx is None:
    print("WARNING: ReSpeaker speaker not found.")

if os.path.exists(CONFIG_PATH):
    with open(CONFIG_PATH) as f:
        config = yaml.safe_load(f) or {}
else:
    config = {}

config.setdefault("audio", {})
config["audio"]["mic_device_index"] = mic_idx
config["audio"]["speaker_device_index"] = spk_idx
config["audio"]["sample_rate"] = 16000

with open(CONFIG_PATH, "w") as f:
    yaml.dump(config, f, default_flow_style=False)

print(f"Mic    : [{mic_idx}] {mic_name}")
print(f"Speaker: [{spk_idx}] {spk_name}")
print(f"Config written to {CONFIG_PATH}")
