#!/usr/bin/env python3
import subprocess, sys, os, yaml
import sounddevice as sd
def run(cmd):
    r = subprocess.run(cmd,shell=True,capture_output=True,text=True,timeout=5)
    return r.stdout.strip()
print("
=== JARVIS Audio Setup ===")
usb = run("lsusb")
for n in ["reSpeaker","Brio","Jieli"]:
    s = "FOUND" if n.lower() in usb.lower() else "not connected"
    print(f"  {n}: {s}")
mic_idx=None
mic_ch=1
mic_name="none"
for p in ["respeaker","xvf3800","brio"]:
    if mic_idx is not None: break
    for i,d in enumerate(sd.query_devices()):
        if d["max_input_channels"]>0 and p in d["name"].lower():
            mic_idx=i;mic_name=d["name"];mic_ch=2 if "respeaker" in p else 1;break
if mic_idx is None: print("  ERROR: No mic found!");sys.exit(1)
print(f"  Mic: device {mic_idx} = {mic_name} ({mic_ch}ch)")
sinks=run("pactl list short sinks")
for kw in ["reSpeaker","Seeed","Jieli","Composite"]:
    for line in sinks.split(chr(10)):
        if kw in line:
            sn=line.split()[1];run(f"pactl set-default-sink {sn}");run(f"pactl set-sink-volume {sn} 100%")
            print(f"  Speaker: {kw}");break
    else: continue
    break
sources=run("pactl list short sources")
for kw in ["reSpeaker","Seeed","Brio"]:
    for line in sources.split(chr(10)):
        if kw in line and "monitor" not in line:
            sn=line.split()[1];run(f"pactl set-default-source {sn}")
            print(f"  Input: {kw}");break
    else: continue
    break
cp=os.path.expanduser("~/jarvis_v32/config.yaml")
cfg=yaml.safe_load(open(cp))
cfg["audio"]["mic_device_index"]=mic_idx
yaml.dump(cfg,open(cp,"w"),default_flow_style=False)
print(f"  Config updated: mic={mic_idx}")
print("=== Audio Ready! Starting JARVIS... ===
")
