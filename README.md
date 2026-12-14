# Shorts Autopilot

## Current architecture (zero-cost, no card)
- **Dashboard + API + OAuth callbacks:** Modal web endpoint (`modal_app.py`, 0.25 CPU, runs only on request). Open the Modal URL in a browser; unlock with `WORKER_KEY` (or `ADMIN_KEY` if set in the Modal secret).
- **Rendering + uploads:** GitHub Actions (`.github/workflows/autopilot.yml`), hourly. A cheap check runs first; FFmpeg is installed and a video rendered only when a job is due. Private repos get 2,000 free Actions minutes/month; 3 Shorts/day uses roughly 1,000-1,400. Add the secrets listed in the workflow under GitHub → Settings → Secrets → Actions.
- **Transcription:** Gemini (Groq optional: used only if `GROQ_API_KEY` is set).
- **Approval mode:** enable "Approve each video before it is scheduled" in tab 5; videos upload private and wait for your Approve click.
- Vercel is no longer used.
- Lead time must be 60-120 minutes because the runner is hourly.

## Original starter notes

Independent implementation based on the supplied workflow handbook, not the original repository. Five tabs: Source & Calendar, AI Director, Render, Canva, YouTube. Default 3 per day (hard cap 3), per-video editable dates/times, IST, cloud processing, original/authorized media only. **Initially paused.**

## What works / what is not verified
- Local JS/Python syntax, six unit tests (including mocked pagination and 300-source scheduling), 3-second real 1080x1920 audio/video render smoke test.
- Cloud deployment, real Meta/Google/Canva OAuth, Groq/Gemini calls, full-length visual quality, live upload, production costs and permissions are NOT tested. This is a starter, not a deployed production service. Original reference's 24 fully animated scenes and lip sync are NOT reproduced: this uses simpler original procedural illustrations with zoom motion and segment captions. No third-party source code copied. AI Director stage is automatic, not an interactive scene editor.
- Instagram import is for your authorized Professional account, paginated via Meta Graph API; no scraping, arbitrary profile downloading, or login-cookie bypass. YouTube Data API imports channel metadata and ≤3-minute candidates, not guaranteed Shorts classification. For each YouTube source supply a licensed original in the private Supabase bucket and confirm rights. For Instagram confirm rights; authorized Graph media URL is fetched at runtime. Rights confirmation per source is required.
- Canva is optional, requires eligible plan and configured brand template, uses OAuth, and retains design/assets for manual cleanup. It is not a detector bypass. No guarantee of reach, copyright clearance, or monetization. The API cannot preflight all Content ID claims; check YouTube Studio. No paid fallback.
- The job worker deletes local temp files when an attempt ends, including failure; it retains source originals in Supabase so retries remain possible. Cloud files in Canva and source originals are not auto-deleted. No automatic downloads to device. A successful upload is stored before scheduling, and ambiguous uploads are held, not blindly repeated.
- Daily timing edits apply to individual pending jobs. Manual day button starts the next eligible job; cron processes further due jobs. Pausing prevents new uploads/schedules but does not cancel already scheduled YouTube publications. Monthly attempt cap is a workload guard, NOT a hard monetary cap. Confirm Modal budget controls before enabling; stop if credits or other free quotas are at risk. No promise of perpetual ₹0.

## Setup (owner must authorize accounts)
1. Create a new private GitHub repo (do not overwrite the reference project); extract this archive, commit all files except secrets. Install Python 3.12 and Node 22 locally or use a trusted developer terminal. `python -m venv .venv`, activate, `pip install -r requirements.txt`. Install FFmpeg for local smoke test. `npm test`, `python -m unittest discover -s tests -v`, `python -m tests.render_smoke`.
2. Create Supabase free project; run `schema.sql` in SQL editor. Keep `originals` bucket private. Copy project URL and service role key privately into Modal secrets. Do not paste them into Claude/chat or commit. Check free storage/file size limits; compress authorized originals if needed.
3. Create Modal Starter account, `modal setup`. Create secret named `shorts-config` in Modal dashboard with variables in `.env.example`. Generate `WORKER_KEY` and Vercel `ADMIN_KEY` separately with `python -c "import secrets; print(secrets.token_urlsafe(32))"`; generate `TOKEN_ENCRYPTION_KEY` with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Add Groq/Gemini free-tier API keys, verify model IDs and limits. Leave optional Meta/Canva values unset until needed. Deploy with `modal deploy modal_app.py`. Record the displayed ASGI web endpoint URL, including scheme; set `OAUTH_BASE_URL` to this origin without trailing slash in Modal secret. Redeploy after secret changes. Review compute credit usage and provider budget limits (https://modal.com/pricing). Cron is every 10 minutes and initially paused in DB.
4. Google Cloud Console: enable YouTube Data API v3, create restricted API key for metadata; OAuth web application client, register exact redirect `https://<your-modal-web-host>/oauth/youtube`. Configure consent screen and owner account. Testing OAuth refresh tokens may expire after 7 days; use appropriate production consent configuration and verification if required. Enter keys in Modal secret only. Do not enable paid billing without owner approval.
5. Optional Instagram: authorize a Professional Instagram account linked to a Facebook Page via Meta developer app with appropriate permissions to list own media. Supply `META_IG_USER_ID`, `META_ACCESS_TOKEN`, and supported `META_GRAPH_VERSION` (verify current supported version against Meta docs; example is not a guarantee). Token refresh/renewal is owner-managed. No session cookie needed.
6. Optional Canva: create Canva Connect integration with required scopes, register `https://<your-modal-web-host>/oauth/canva`; create/publish a 1080×1920 brand template with a video-compatible image field named `video`. Set client ID, secret, template ID and field in Modal. Eligible Canva subscription required beyond trial. Keep Canva off until actual export test passes.
7. Vercel: import private GitHub repo, Framework Preset Other, output `public`, set `WORKER_URL` to exact Modal web URL, `WORKER_KEY` (same value as Modal), `ADMIN_KEY` (separate) in project environment. Deploy; GitHub pushes to main trigger subsequent deploys. Alternatively `npx vercel --prod` from authorized terminal; no credentials baked into files. Vercel Hobby terms apply (personal noncommercial use); confirm account eligibility. If monetized use requires paid plan, use a suitable compliant free dashboard host or run locally; do not assume free Vercel for commercial use.
8. Open dashboard; enter admin key (memory only). Tab 5 Connect YouTube, return and unlock again. Set kids/disclosure explicitly; leave paused. Tab 1 import source, confirm rights + original path, create future calendar (1 test video first). Tab 4 optionally connect Canva and enable only after private export test. Enable autopilot only after owner confirms target channel and a test slot. Worker uploads private first, then schedules after processing; inspect it in YouTube Studio well before due time. For a private-only dry run, pause after upload before next cron or use a separate test channel; do not assume this is a guaranteed private-only mode. Verify publishing and cost on test channel before production. Review errors and held jobs before retrying; never reupload ambiguous job without reconciliation.

## Commands
```
npm test
python -m compileall -q worker modal_app.py
python -m unittest discover -s tests -v
python -m tests.render_smoke
modal deploy modal_app.py
```
Reference docs: https://developers.google.com/youtube/data/reference/rest/v3/videos ; https://www.canva.dev/docs/apps/rest-apis/reference/autofills/create-design-autofill-job/ ; https://modal.com/pricing .
