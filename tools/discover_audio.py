#!/usr/bin/env python3
# tools/discover_audio.py
# Permanent audio configuration for JARVIS V32.
# Finds the ReSpeaker by name, configures PulseAudio, sets ALSA volumes,
# and updates config.yaml with correct device indices.
# Run at every session start and automatically at boot via systemd.

import sys
import subprocess
import sounddevice as sd
import yaml
from pathlib import Path

PROJECT_ROOT      = Path(__file__).parent.parent
CONFIG_PATH       = PROJECT_ROOT / "config.yaml"
RESPEAKER_KEYWORD = "respeaker"
PULSE_SPEAKER_DEV = 31


def find_respeaker_mic():
    """Find the ReSpeaker microphone device index by searching device names."""
    devices = sd.query_devices()
    for i, dev in enumerate(devices):
        if RESPEAKER_KEYWORD in dev["name"].lower() and dev["max_input_channels"] > 0:
            return i, dev["name"]
    return None, None


def find_respeaker_pulse_sink():
    """Find the ReSpeaker PulseAudio sink name by searching pactl output."""
    try:
        result = subprocess.run(
            ["pactl", "list", "sinks", "short"],
            capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.splitlines():
            if any(kw in line.lower() for kw in ["respeaker", "seeed", "xvf3800"]):
                parts = line.split()
                if len(parts) >= 2:
                    return parts[1]
    except Exception as e:
        print(f"WARNING: Could not search PulseAudio sinks: {e}")
    return None


def set_pulseaudio_default(sink_name):
    """Set PulseAudio default sink to the ReSpeaker."""
    if not sink_name:
        print("WARNING: No ReSpeaker PulseAudio sink found -- skipping")
        return
    try:
        result = subprocess.run(
            ["pactl", "set-default-sink", sink_name],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0:
            print(f"PulseAudio default sink set to ReSpeaker")
        else:
            print(f"WARNING: pactl failed: {result.stderr.strip()}")
    except Exception as e:
        print(f"WARNING: PulseAudio setup failed: {e}")


def set_alsa_volumes():
    """Set ReSpeaker ALSA PCM output volumes to maximum."""
    try:
        subprocess.run(
            ["amixer", "-c", "Array", "sset", "PCM,0", "100%"],
            capture_output=True, timeout=5
        )
        subprocess.run(
            ["amixer", "-c", "Array", "sset", "PCM,1", "100%"],
            capture_output=True, timeout=5
        )
        print("ALSA PCM volumes set to 100%")
    except Exception as e:
        print(f"WARNING: ALSA volume setup failed: {e}")


def verify_pulseaudio_default(expected_sink):
    """Check that the PulseAudio default sink is the ReSpeaker."""
    try:
        result = subprocess.run(
            ["pactl", "info"],
            capture_output=True, text=True, timeout=5
        )
        for line in result.stdout.splitlines():
            if "Default Sink:" in line:
                current = line.split(":", 1)[1].strip()
                if expected_sink and expected_sink in current:
                    print(f"PulseAudio default sink verified OK")
                    return True
                else:
                    print(f"WARNING: Default sink is '{current}' not ReSpeaker")
                    return False
    except Exception as e:
        print(f"WARNING: Could not verify PulseAudio: {e}")
    return False


def update_config(mic_index, speaker_index):
    """Write discovered device indices to config.yaml."""
    with open(CONFIG_PATH, "r") as f:
        config = yaml.safe_load(f)
    config["audio"]["mic_device_index"]     = mic_index
    config["audio"]["speaker_device_index"] = speaker_index
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(config, f)


def main():
    print("=== JARVIS V32 Audio Setup ===")
    all_ok = True

    # Step 1: Find ReSpeaker microphone
    mic_index, mic_name = find_respeaker_mic()
    if mic_index is None:
        print("ERROR: ReSpeaker microphone not found!")
        print("Check the ReSpeaker is plugged into the blue USB 3.0 port.")
        sys.exit(1)
    print(f"Mic    : [{mic_index}] {mic_name}")

    # Step 2: Speaker is always PulseAudio
    speaker_index = PULSE_SPEAKER_DEV
    print(f"Speaker: [{speaker_index}] PulseAudio (routes to ReSpeaker)")

    # Step 3: Find ReSpeaker PulseAudio sink name
    sink_name = find_respeaker_pulse_sink()
    if sink_name:
        print(f"Sink   : {sink_name}")
    else:
        print("WARNING: ReSpeaker PulseAudio sink not found -- is PulseAudio running?")
        all_ok = False

    # Step 4: Set PulseAudio default
    set_pulseaudio_default(sink_name)

    # Step 5: Set ALSA volumes
    set_alsa_volumes()

    # Step 6: Verify PulseAudio is routing correctly
    verify_pulseaudio_default(sink_name)

    # Step 7: Update config.yaml
    update_config(mic_index, speaker_index)
    print(f"Config written to {CONFIG_PATH}")

    if all_ok:
        print("=== Audio Setup Complete -- All OK ===")
    else:
        print("=== Audio Setup Complete -- with warnings ===")


if __name__ == "__main__":
    main()