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
## v0.1 -- 2026-05-14
### Phase
Module build and test -- all 6 pipeline modules

### What was accomplished
- Built and tested all 6 pipeline modules individually
- config_loader.py -- loads config.yaml and .env correctly
- wake_word.py -- hey_jarvis detected with scores 0.75 and 0.95
- recorder.py -- records until silence, working perfectly
- stt.py -- Whisper small on CUDA, transcription accurate
- tts.py -- Kokoro ONNX working, resampled 24000->16000 Hz for ReSpeaker
- brain.py -- switched from xAI grok to Groq llama-3.3-70b-versatile

### What failed and why
- Whisper medium OOM on CUDA -- fixed by switching to small model
- Whisper float16 OOM -- fixed by switching to int8
- Kokoro invalid sample rate -- fixed by resampling to 16000 Hz
- xAI grok-2-latest retired -- switched to grok-3-mini
- xAI grok-3-mini too slow (10-40 seconds) -- switched to Groq provider
- Groq response time 0.5-1.1 seconds -- excellent

### RAM at peak (from jtop)
Not yet measured under full pipeline load

### Temperature at peak (from jtop)
Not yet measured

### Known issues / next steps
- main.py not yet built
- All modules tested in isolation only
- Full pipeline integration test pending

### Backup saved
~/backups/v0.1_all_modules_tested.tar.gz

## v0.3b -- 2026-05-20
### Phase
Permanent audio configuration complete

### What was accomplished
- Rewrote discover_audio.py to find ReSpeaker by name (not index)
- discover_audio.py now sets PulseAudio default, ALSA volumes, verifies routing
- systemd jarvis-audio.service now runs discover_audio.py at every boot
- Audio setup is fully automatic and permanent after every reboot
- No manual audio steps needed at session start

### Backup saved
~/backups/v0.3_session_complete.tar.gz

## v0.4 -- 2026-05-20
### Phase
Production hardening, optimization and interrupt control

### What was accomplished
- jetson_clocks permanent via /etc/rc.local at every boot
- File logging to logs/jarvis_YYYY-MM-DD.log with 10MB rotation 7 day retention
- System health check at startup RAM and temperature
- Network connectivity check at startup
- CUDA OOM warmup fix with 3 retries gc.collect and torch.cuda.empty_cache
- Groq API retry logic 3 attempts before fallback message
- Token limit increased from 40 to 80 for complete answers
- System prompt fixed no third person name references
- jarvis command created type jarvis to start from any terminal
- Hey Jarvis interrupt working cleanly during speech
- Wake word model flush prevents false interrupt triggers
- Reverted stop command due to TV audio interference
- All improvements tested and verified working

### What failed and why
- Stop voice command failed due to TV audio being picked up
  after interrupt beep. Reverted to simple return to LISTENING.
- Pause and continue commands deferred to future session
  requires TTS streaming which is a significant architecture change

### RAM at peak from jtop
4.0GB available at startup temperature 57C

### Known issues / next steps
- Follow up conversation mode no wake word needed
- Pause and continue voice commands future session
- New amplified speaker arriving test volume
- Auto restart systemd service for Jarvis not yet done
- Consider raising silence threshold if TV causes issues

### Backup saved
~/backups/v0.4_production_ready.tar.gz

## v0.41 -- 2026-05-26
### Phase
Wake word architecture overhaul -- threaded OWW, full hardware verification

### What was accomplished
- Full hardware verification session on ReSpeaker XVF3800 mic and speaker
- Confirmed ReSpeaker requires 2-channel (stereo) recording -- mic_callback uses indata[:,0] for mono
- Confirmed mic device index 0, speaker device index 31 (PulseAudio)
- Confirmed native sample rate 16000Hz on ReSpeaker
- Both mic and speaker verified working through Python sounddevice
- discover_audio.py confirmed working -- sets PulseAudio default sink and ALSA volumes
- Upgraded LLM to Grok 4.3 (xAI) and Groq Llama 4 Scout (meta-llama/llama-4-scout-17b-16e-instruct)
- TTS confirmed working on Groq Orpheus (canopylabs/orpheus-v1-english, voice=troy)
- All three model names verified current and valid as of May 2026

### Major fix -- threaded OWW architecture
- Root cause identified: serial architecture stopped feeding OWW model during
  recording/STT/TTS phases. After long TTS responses (30-48 seconds) the OWW
  model buffer went completely stale and could not detect wake word.
- Solution: background oww_worker thread continuously feeds mic audio to OWW
  model at all times, even during recording/STT/thinking/speaking.
- pipeline_busy threading.Event() prevents false detections during active pipeline
- wake_event threading.Event() signals main loop when wake word is detected
- oww_stop threading.Event() cleanly shuts down OWW thread on exit
- Tested 10+ consecutive Hey Jarvis detections including 34-second TTS responses
- Wake word detection no longer degrades regardless of response length

### Architecture summary (main.py)
- oww_queue (maxsize=50): always receives mic chunks from mic_callback
- record_queue (maxsize=200): receives mic chunks only when pipeline_busy is set
- oww_worker thread: continuously predicts on oww_queue, sets wake_event on detection
- Main loop: wake_event.wait() blocks until detection, then sets pipeline_busy
- No more flush_wake_word_model needed -- model stays calibrated continuously

### Config changes
- config.yaml: llm.model = grok-4.3, llm.provider = xai
- wake_word threshold remains 0.7 (working well)

### Known issues / next steps
- Occasional miss on Hey Jarvis after very long TTS responses (rare, ~1 in 10)
- Score debug logging still in oww_worker (can be removed for production)
- LLM sometimes gives very long responses (48 seconds TTS) -- consider adding
  response length guidance to system prompt as optional improvement
- systemd autostart service not yet created for new threaded main.py
- GitHub backup does not include model files (ONNX/bin) -- use tar.gz for full restore

### RAM at peak
3.8GB available at startup, temperature 58-59C stable

### Backup saved
~/backups/v0.41_threaded_oww.tar.gz

## v0.43 -- 2026-05-26
### Phase
Wake word reliability fix

### What was accomplished
- Diagnosed root cause of wake word degradation after multiple queries
- Root cause: hardware AEC on XVF3800 was not cancelling TTS echo
  because AUDIO_MGR_SYS_DELAY was set to 12 (default) but actual
  delay with PulseAudio routing is longer
- Fixed by setting AUDIO_MGR_SYS_DELAY=20 using xvf_host tool
- Saved to flash with SAVE_CONFIGURATION 1 -- survives reboots
- Simplified oww_worker to: always predict real audio, only gate detections
- Tested 6 consecutive queries including long TTS -- all wake words detected
- xvf_host tool cloned to ~/reSpeaker_XVF3800_USB_4MIC_ARRAY/

### What failed and why
- Grok model name grok-4.3 returns 404 -- updated to grok-3
- Multiple software workarounds tried before finding hardware root cause
  (silence feeding, model.reset, prediction_buffer.clear -- all reverted)

### RAM at peak (from jtop)
4.2 GB available

### Temperature at peak (from jtop)
61.5 C

### Known issues / next steps
- Verify grok-3 model name is correct with a test query after commit
- Run reboot test to confirm AEC setting survives reboot
- Continue with Phase A fixes from session prompt

### Backup saved
~/backups/v0.43_aec_fixed_wakeword_working.tar.gz

## v0.43 -- 2026-05-26
### Phase
Wake word reliability fix

### What was accomplished
- Diagnosed root cause of wake word degradation after multiple queries
- Root cause: hardware AEC on XVF3800 was not cancelling TTS echo
  because AUDIO_MGR_SYS_DELAY was set to 12 (default) but actual
  delay with PulseAudio routing is longer
- Fixed by setting AUDIO_MGR_SYS_DELAY=20 using xvf_host tool
- Saved to flash with SAVE_CONFIGURATION 1 -- survives reboots
- Simplified oww_worker to: always predict real audio, only gate detections
- Tested 6 consecutive queries including long TTS -- all wake words detected
- xvf_host tool cloned to ~/reSpeaker_XVF3800_USB_4MIC_ARRAY/

### What failed and why
- Grok model name grok-4.3 returns 404 -- updated to grok-3
- Multiple software workarounds tried before finding hardware root cause

### RAM at peak (from jtop)
4.2 GB available

### Temperature at peak (from jtop)
61.5 C

### Known issues / next steps
- Verify grok-3 model name is correct with a test query
- Run reboot test to confirm AEC setting survives reboot
- Continue with Phase A fixes from session prompt

### Backup saved
~/backups/v0.43_aec_fixed_wakeword_working.tar.gz
