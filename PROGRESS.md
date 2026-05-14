# JARVIS V32 -- Project Progress Log

## v0.1 -- SETUP STARTED
### Phase
Setup
### What was accomplished
Jetson booting from NVMe. Project directory created at ~/jarvis_v32
on NVMe. Venv initialized. Git repo initialized.
### Known issues / next steps
- Complete all setup phases before beginning pipeline development

## v0.2 -- SETUP COMPLETE
### Phase
Setup -- all phases complete
### What was accomplished
- Jetson booting from NVMe -- SD card removed permanently
- 8GB swap file active on NVMe
- JetPack 6.2 R36.4.7 verified
- MAXN SUPER power mode confirmed using p3767_0004_super config
- jetson_clocks run -- all 6 CPU cores and GPU at maximum
- Fan set permanently via rc.local
- All system packages installed including Caddy, Avahi, ffmpeg, espeak
- jtop 4.3.2 and watchdog installed
- Git identity configured
- PyTorch 2.11.0 CUDA confirmed
- libcudss manually installed to fix missing library
- CTranslate2 4.7.1 built from source with CUDA
- All Python packages installed and import tested
- ReSpeaker XVF3800 firmware flashed to USB mode v2.0.7
- Mic recording confirmed working on card 2 device index 24
- kokoro-v1.0.onnx, voices-v1.0.bin, hey_jarvis.onnx downloaded
- discover_audio.py created and working
- config.yaml created and populated with device indices
- requirements.txt saved

### Lessons learned
- Use --index-url not --extra-index-url for Jetson PyTorch
- CTranslate2 must be built from source -- PyPI wheel is CPU-only
- libcudss not in Jetson apt repos -- must download manually from NVIDIA
- ReSpeaker XVF3800 with ESP32S3 ships with I2S firmware -- must flash USB firmware v2.0.7
- Use XMOS side USB-C port (near 3.5mm jack) for firmware flashing
- Safe Mode: hold Mute button while plugging in USB
- Jetson p3767-0005 needs p3767_0004_super nvpmodel config for MAXN SUPER
- NumPy must stay at 2.x for kokoro-onnx and pyannote compatibility

### Known issues / next steps
- Speaker volume low -- needs powered speaker
- Grok API key not yet entered in .env
- Phase 7 HTTPS/mDNS not yet complete
- Phase 8 GitHub push and backup not yet complete
- HuggingFace license for pyannote not yet accepted

### Backup saved
~/backups/v0.2_setup_complete.tar.gz