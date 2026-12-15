# PROGRESS (resume here)

## Live
- Dashboard + API: Modal web app `https://paneermasala8822--shorts-autopilot-web.us-east.modal.run` (unlock = WORKER_KEY, first word only of that line in owner's keys file).
- Renderer: GitHub Actions hourly (`.github/workflows/autopilot.yml`), only installs FFmpeg when a job is due.
- DB: Supabase (settings/sources/jobs/credentials). YouTube connected: **UNSEEN SACH** (UC22Fc2UFh05yXnuHaHpATsA). Autopilot **paused**. made_for_kids=false, synthetic=false.
- Google OAuth app `shorts-autopilot-517717` (kumar.rohan192007) in Production. GitHub secrets: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, TOKEN_ENCRYPTION_KEY, GEMINI_API_KEY, GOOGLE_CLIENT_ID/SECRET, YOUTUBE_API_KEY.

## Done
- Media Tray (`worker/tray.py`, tab 1 UI): Backblaze B2 10 GB, browser→cloud direct upload, rights checkbox, usage bar, delete, auto-delete after upload. Mock-tested only.
- Audio engine (`render.AUDIO_CHAIN`): FFmpeg denoise, silence trim, compressor, loudnorm -14 LUFS. Tested locally.
- Review/approval mode, Gemini transcription + director, procedural visuals.

## Media Tray LIVE
- B2 bucket `unseensach-tray-517717` (private), key `shorts-autopilot` (All buckets R/W). Modal secret `shorts-b2` set; real upload/list/delete verified via API; CORS set for dashboard origin.
- GitHub secrets B2_KEY_ID, B2_BUCKET set; B2_APP_KEY pasted by owner (verify in repo settings).

## Next (in order)
1. Upload 1 owned file in tray → Build calendar → `run_day` → watch Actions run → verify private video on UNSEEN SACH (review mode ON).
2. Original-script mode for metadata-only sources: Gemini script → Kokoro TTS (`kokoro-onnx`, int8 model, voices hf_alpha/hm_omega for Hindi) → existing `render()`; save voiceover to tray `generated/`. Verified locally: kokoro-onnx int8 (92 MB) + voices (28 MB) speak Hindi (lang="hi", voice hf_alpha) on CPU, ~3.5x slower than real time (60 s voice ≈ 3.5 min); cache models with actions/cache.
3. Background music: tray `music/` file mixed with sidechaincompress ducking.
4. Multi-channel profiles (channels table; creds key `youtube:<channel>`), global emergency pause, events log, cost panel, 300-item calendar cap.
5. Instagram: own account (Graph API) or Business Discovery metadata — needs Meta app + token.

## Won't do
- Downloading/ripping media from third-party pages/channels without permission.

## E2E test — PASSED to upload (2026-12-15)
Tray audio → clean chain → Gemini (gemini-flash-latest) → render → YouTube upload, video id `uygiIRHtLwM` on UNSEEN SACH (review mode, upload private). Fixes on the way: B2 creds read from encrypted Supabase copy, secrets sanitized, Gemini retry on 503. Awaiting owner approval before public publishing.

## 3D Studio (2026-12-15) — primary renderer
- `studio3d/`: JSON-driven Three.js scene (r170, MIT) rendered deterministically by `render.mjs` from cinematic-3d-video (MIT, vendored, attribution in LICENSE files). Headless Chrome + FFmpeg, no GPU service.
- Views: x-ray human body, chest, beating anatomical heart (great vessels, coronaries), systemic circulation with flowing cells, inside-artery red blood cells. HTML word-by-word Hindi subtitles, hook, label, DP watermark, end card.
- `worker/studio3d.py` compiles director JSON (kind/label per segment) into a compact plan; `render.py` uses 3D when topics fit, else the 2D skia engine (`worker/science.py`, temporary fallback).
- Local demo verified (31.4 s, 1080x1920, h264+aac). Cloud run pending. Next: dashboard 3D Studio tab (preview/regenerate), more 3D views (brain, lungs, cells/DNA, molecules, space), licensed GLB anatomy (Z-Anatomy CC BY-SA, attribution) cached in B2.
