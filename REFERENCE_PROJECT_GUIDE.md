# OSHO REFRAMED ECOSYSTEM — Complete Project Handbook

> **One file, everything.** Give this file (or the GitHub repo) to any developer or AI assistant. With this file alone they should be able to understand, run, change and deploy the project.
>
> **No passwords, tokens, cookies or keys are written here, or anywhere in the repo, ever.** Secrets live only in the hosting dashboard (Vercel → Environment Variables). Never paste a secret into chat, code, commits or docs.
>
> Last updated: 10 Dec 2026 · GitHub commit `2c382bd` and later.

---

## 0. Quick facts

| Item | Value |
|---|---|
| Live app | **https://osho-reframed-ecosystem.vercel.app** |
| Hosting | **Vercel** (Hobby/free). Every push to `main` auto-deploys. Functions run in **Mumbai (`bom1`)**, set in `vercel.json`. |
| Old hosting | Netlify site `oshotool.netlify.app`. **Not used any more**: its free build credits ran out, so production deploys are paused and it serves an old version. `netlify.toml` is still in the repo, harmless. |
| Code | GitHub `paneermasala43/osho-reframed-ecosystem`, branch `main` |
| Brand | Instagram page **@osho.reframed**. The default watermark DP is `public/brand/dp.png`. |
| Owner | Rohan Kumar (name shown in the footer) |
| Language of UI text | Hinglish (Hindi in Latin script) mixed with English. Keep that style. |

---

## 1. What the app does

A free web app that turns an Instagram reel's **audio** into an **animated 9:16 (1080×1920) storytelling video**. It uses an original 2D painted "wise master" character inspired by the spiritual-talk genre (see §7), disciples under a banyan tree, and story/metaphor scenes. One click makes **three platform videos**: Instagram Reel, YouTube Shorts and Facebook Reel. Each gets its own caption and hashtags.

### The 3 steps (the UI)

The header shows a 3-step nav. It is always visible and locked while rendering. The **Media Tray** button sits next to it.

1. **Reel Link → MP3**
   - Content Calendar (top) plus the reel-link box. The link goes to the server, which returns a media URL. The browser converts it to MP3 and saves it to the Media Tray.
   - A file upload (MP3/M4A/WAV/MP4) is the always-working fallback.
   - Also on this step: the Watermark card and saved Projects.
2. **Scenes + AI Director**
   - Transcription (cloud Groq or in-browser Whisper), an editable subtitle list and a hook line.
   - Automatic scene planning, then an optional AI Director that picks scenes, gestures, cameras, the hook, captions and hashtags.
   - A live canvas preview synced to the audio.
3. **Render 3 Platforms**
   - Options: watermark, subtitles, music, progress bar. A length slider for YT and FB.
   - Render runs in the browser through WebCodecs.
   - **Final videos board** (`components/ResultsBoard.tsx`): every finished reel appears as a **numbered group** (1 = first made). The **newest group is on top**. Each group shows its 3 videos big (Instagram · Facebook · YouTube Shorts), and under each video: a player with a seek slider, **Download**, a Cover PNG (only for the render just made), and that platform's caption + hashtags with a copy-icon button.
   - The groups come from `ore.results`, so they stay after a reload. Step 3 stays reachable whenever results exist, even with no audio loaded. Captions are editable per group (saved with `updateCaption`). "↻ Captions dobara likho" appears on the group of the reel loaded right now. "✕ Hatao" removes a group.

### Output specs

- **Video:** 1080×1920, 30 fps, H.264 (falls back to HEVC/VP9/AV1), 7 Mbps.
- **Audio:** AAC (falls back to Opus), 192 kbps.
- **Instagram:** full audio, trailing silence trimmed. Then a **2.5 s "Follow @username" end card**.
- **YouTube Shorts:** slider default **175 s** (Shorts allow up to 3 min, including the end card). Any audio up to that length is used in full.
- **Facebook Reel:** slider default **87 s** (FB Reels allow up to 90 s). Longer audio is cut at the **last full sentence** before the limit, never mid-word.
- The cut logic is `findCutPoint` in `lib/platforms.ts`. It prefers sentence end, then transcript chunk end, then the quietest pause.
- Identical cuts (e.g. a short audio) render once and are reused.

---

## 2. Tech stack

- **Next.js 16.5.1** (App Router, Turbopack), with `cacheComponents: true` and `partialPrefetching: true` in `next.config.ts`.
  - ⚠ This Next.js version has breaking changes. `AGENTS.md` says: read `node_modules/next/dist/docs/` before writing code.
  - ⚠ With `cacheComponents`, route-segment `export const runtime` / `export const dynamic` **breaks the build**. `export const maxDuration` is fine (all API routes use `26`).
  - ⚠ `preferredRegion` is deprecated, so the region is set in `vercel.json` instead.
- **React 19.3**, **TypeScript 5**, **Tailwind CSS 4.3** (through the `@tailwindcss/turbopack` loader in `next.config.ts`), and **zustand 5** for state.
- **mediabunny 1.66** for the MP4 muxer (WebCodecs) and as a decode fallback. **Import it statically only**; a dynamic import gives a "loaded twice" warning.
- **@breezystack/lamejs** for MP3 encoding (256 kbps).
- **transformers.js** (Whisper) in a module worker, `public/whisper-worker.js`, loaded from jsDelivr.
- **Canvas 2D procedural engine.** Every character and scene is drawn in code. There are no image assets except the logo.
- **Fonts** (next/font/google): Inter (UI), Noto Sans Devanagari (Hindi canvas captions), Doto (dot-matrix footer).
- **Cross-origin isolation** is set in `next.config.ts` headers: `COOP: same-origin` and `COEP: credentialless`. This enables SharedArrayBuffer for multi-threaded Whisper. Any new third-party embed must be CORS-friendly or it will be blocked.

---

## 3. File map

```
app/
  layout.tsx              fonts, metadata, theme script (next/script beforeInteractive → html.light), suppressHydrationWarning
  page.tsx                renders <Studio/>
  globals.css             theme tokens (gold accent #f2c14e), html.light overrides, glitch + marquee CSS
  icon.png, apple-icon.png  favicons from the DP
  api/extract/route.ts    GET → which link engines are configured · POST {url, engine} → {mediaUrl, kind, engine}
  api/media/route.ts      streaming CDN proxy (host allowlist: *.cdninstagram.com, *.fbcdn.net, the cobalt host)
  api/profile/route.ts    list a profile's reels for the Content Calendar (Graph API or session)
  api/transcribe/route.ts Groq Whisper cloud transcription (GROQ_API_KEY)
  api/director/route.ts   AI Director via Gemini (GEMINI_API_KEY); the browser falls back to Pollinations
components/
  Studio.tsx              header (DP, title, light/dark toggle), 3-step nav + Media Tray button, AutopilotBar, steps, footer; runs autoClean() on mount
  StepUpload.tsx          Step 1: ContentCalendar, LinkToMp3, file upload (→ MP3), WatermarkCard, ProjectsPanel
  ContentCalendar.tsx     Instagram page → date-wise reel calendar; red "Unlink page · naya page add karo"; 1-click bookmark; paste-links box
  LinkToMp3.tsx           reel link → /api/extract → /api/media → MP3 into the Media Tray; engine dropdown; red "Website band hai?" hides an engine
  WatermarkCard.tsx       saved DP + @username; Edit → upload/text → Save
  ProjectsPanel.tsx       saved projects (open/delete)
  StepScenes.tsx          Step 2: model pick + transcription, subtitle editor, hook, scene list, live preview, project save; autopilot "scenes" stage
  AiDirector.tsx          "AI khud karega" (server/Pollinations) or "Apne AI se" (copy prompt → paste the JSON answer)
  Preview.tsx             540×960 canvas synced to <audio>
  StepRender.tsx          Step 3: options, platform cards + length sliders, renderAll(); manual "Render karo" and autopilot both save the result as a new group
  ResultsBoard.tsx        Step 3 final page: numbered groups (newest on top), 3 big players + Download + caption/copy under each
  MediaTray.tsx           IndexedDB file tray (play/use/download/delete); downloading a video also auto-deletes it
  AutopilotBar.tsx        progress bar for one-click autopilot (stages 1/3 MP3 · 2/3 Scenes + AI · 3/3 Render) + Stop
  Footer.tsx              "made in INDIA with love", glitch "ROHAN KUMAR", LinkedIn link, warning marquee
  hooks.ts                useLogo(src) → HTMLImageElement
  ui.tsx                  Button, Card, Progress, Notice, Waveform
lib/
  types.ts                SCENE_KINDS (24) + SCENE_INFO meanings, CAMERAS, TRANSITIONS, GESTURES, Scene, RenderProject
  store.ts                zustand store (see §6)
  audio.ts                decode, MP3 encode, resample, 16 kHz Whisper input, peaks, loudness envelope (30 fps)
  transcribe.ts           Whisper worker wrapper + probeCapabilities (cloud / WebGPU / WASM)
  planner.ts              keyword (Hindi/Hinglish/English) → scene kind; 3–5 s cuts at sentence ends/pauses; anti-repetition
  director.ts             buildDirectorPrompt(), tolerant JSON parser applyDirectorJson(), askDirector(), offline fallback captions
  captions.ts             per-platform post text: POST_LIMITS {youtube:100, instagram:2200, facebook:600}, composePost, generatePosts, charCount
  platforms.ts            PLATFORMS, DEFAULT_LIMITS {instagram:null, youtube:175, facebook:87}, END_CARD_SECONDS 2.5, findCutPoint, trimTrailingSilence
  project.ts              buildProject() → RenderProject for one output (duration = contentEnd + end card)
  soundtrack.ts           OfflineAudioContext mix: voice (cut + fade) + generated tanpura drone, ducked under the voice
  exporter.ts             exportMp4() (WebCodecs via mediabunny) + renderCover() PNG
  fonts.ts                CAPTION_FONT, ensureCaptionFont()
  branding.ts             username/logo helpers (localStorage), cleanUsername, loadImage
  projects.ts             saved projects in localStorage (max 30)
  mediaStore.ts           IndexedDB "osho-reframed-ecosystem" / store "media"; quota check
  linkAudio.ts            fetchReelAudio() + ingestAudio() used by the autopilot
  calendar.ts             calendar state, autopilotNext() (records ok/fail, fails counter, starts next)
  results.ts              finished-reel results, afterDownload/markDownloaded (auto-delete), autoClean, codeFromLink
  bookmarklet.ts          "📌 OSHO Reels" bookmark code (runs on instagram.com, sends codes back to location.origin)
  aiImages.ts             DORMANT: old Pollinations AI-painting feature, no longer called (see §12)
  server/extract.ts       Instagram/Cobalt/public resolvers, profile listing, Graph API, proxy allowlist (server-only)
  engine/
    util.ts               W=1080, H=1920, easing, noise, glow, ellipse, mix(), rgba() (accept #hex and rgb())
    characters.ts         drawGuru (the master), drawDisciple, drawThief
    people.ts             drawPerson (walk cycle, heads: bald/hair/turban/crown/veil/sage), drawChild, heart
    scenes.ts             all 24 scene painters, banyan tree, masterBack (over-shoulder view), parallax layer(), drawSceneKind
    render.ts             Renderer: transitions, vignette, grain, subtitles, hook, watermark, end card, progress bar; ENV_FPS=30
public/
  whisper-worker.js       transformers.js worker
  brand/dp.png, dp.webp   default logo / DP
vercel.json               {"regions": ["bom1"]}
netlify.toml              legacy Netlify config (unused now)
AGENTS.md                 Next.js agent rules (auto-written by `next dev`)
```

---

## 4. Data flow

1. **Get audio (Step 1)**
   - **From a link:** `LinkToMp3` POSTs `{url, engine}` to `/api/extract` and gets `{mediaUrl}`. The browser streams the file through `/api/media?u=…`, keeps it in memory, and runs it through `StepUpload.processBlob`: decode, then encode MP3 at 256 kbps. **Only the MP3** goes into the Media Tray. No MP4 is saved and no outside site opens.
   - **From an upload:** decode, encode MP3 if needed, then `saveMedia` (IndexedDB).
   - Then `store.loadAudio` computes the waveform peaks and the 30 fps loudness envelope, which drives lip-sync, pauses and music ducking.
2. **Transcribe and plan (Step 2)**
   - `probeCapabilities` picks the best model; see §9.
   - Transcription returns `Segment[]` (text + timestamps).
   - `planScenes()` produces `Scene[]`. Cuts land on sentence boundaries or pauses (every ~4 s otherwise). The kind comes from a keyword match and never repeats any of the last 3. A metaphor scene follows every 3 master shots.
3. **AI Director (optional)**
   - `buildDirectorPrompt(scenes, segments, username)` describes every scene kind in words and lists every shot with its time and text. It asks for strict JSON: `{hook, scenes[{shot,kind,gesture,camera}], captions{instagram,youtube_title,youtube_description,facebook}, hashtags[]}`.
   - `applyDirectorJson` strips code fences and trailing commas, and ignores invalid kinds.
   - `askDirector` tries `/api/director` (Gemini) first, then the free Pollinations text API **from the browser**. Only transcript text is sent, never audio.
4. **Render (Step 3)**: `renderAll()` runs per platform:
   1. `findCutPoint` gives `contentEnd`.
   2. `buildProject` (logo = the loaded DP image, **awaited** before rendering so the watermark circle is never blank).
   3. `buildSoundtrack`.
   4. `exportMp4` produces the MP4.
   5. `renderCover` produces the PNG.
   6. The video is saved to the Media Tray.

   Then `generatePosts` builds the captions, `addResult` records the reel, and in autopilot mode `autopilotNext()` starts the next queued reel.
5. **Download → auto-delete**
   - Pressing a platform's Download (in Step 3 or the Media Tray) calls `afterDownload(mediaId)` after ~1.5 s. That deletes the video file from IndexedDB. Once all 3 platforms are downloaded, the reel's MP3 is deleted too and the result is marked `cleaned`.
   - **The group stays on the final page** with its captions (so they can still be copied) until "✕ Hatao" is pressed or the next day starts.
   - `autoClean()` on app start removes files and results older than 2 days that are no longer needed.
   - The calendar's done-map keeps the captions, so a finished reel is never made again.

### Content Calendar + autopilot

- **Linking a page.** A page is linked by username (Graph API or session), by the 📌 bookmark, or by pasting reel links. Reels are spread over days from a start date, **2 per day** by default, oldest or newest first. Stored in `ore.calendar`.
- **One page at a time.** A linked page stays until the user presses the red **"Unlink page · naya page add karo"**. Importing a different page while one is linked is blocked, with a message to unlink first.
- **Making videos.** "▶ Video banao" or "Is din ke sab banao" calls `startAutopilot(codes)`. The pipeline runs in stages: `fetch` (AutopilotBar), then `scenes` (StepScenes), then `render` (StepRender). The tab must stay open.
- **Failures and no-repeat.** A failed reel is **not** counted as made. It shows the reason and a retry button, and `fails` is counted; after 3 fails it is skipped. Reels marked `ok` are never made again.

---

## 5. Server API routes (all in Mumbai `bom1`, `maxDuration = 26`)

| Route | Method | Purpose | Needs |
|---|---|---|---|
| `/api/extract` | GET | `{engines:{instagram,cobalt,public}}`: which link engines are configured | — |
| `/api/extract` | POST `{url, engine}` | reel link → `{mediaUrl, kind, engine}` | `IG_SESSIONID` for the instagram engine |
| `/api/media?u=` | GET | streams an allowlisted CDN URL to the browser | — |
| `/api/profile` | GET | one page of a profile's reels for the calendar | `META_ACCESS_TOKEN`+`META_IG_USER_ID` (preferred) or `IG_SESSIONID` |
| `/api/transcribe` | GET/POST | GET: is Groq configured · POST: audio → segments | `GROQ_API_KEY` |
| `/api/director` | POST `{prompt}` | AI Director JSON via Gemini | `GEMINI_API_KEY` (optional) |

### How the Instagram engine gets a reel (`viaSession` in `lib/server/extract.ts`)

All four tries use the `IG_SESSIONID` cookie plus browser-like headers: Origin, Sec-Fetch-*, X-ASBD-ID, X-IG-WWW-Claim, X-IG-App-ID. It stops at the first one that returns media:

1. `GET /api/v1/media/{id}/info/`. Instagram started answering this with its HTML login page for server requests (Dec 2026).
2. **`POST /graphql/query` with `doc_id=8845758582119845` and `variables={shortcode}`. This is the one that currently works.**
3. The logged-in reel page HTML (scanned for `video_versions` / `video_url`).
4. `/p/{code}/embed/captioned/` with the cookie.

`scanForMedia()` pulls the URL out of any JSON/HTML. If every try fails, the error lists what each one returned, for example `[IG 200 → /path; session format ok]`. The session check reports format only and never prints the value. A logged-out session gives a clear Hinglish message telling the owner to put a fresh `IG_SESSIONID` in Vercel and redeploy.

Engine order in "Auto" mode: `instagram` → `cobalt` → `public`. The anonymous `public` engine almost always fails now; Instagram blocks anonymous requests.

---

## 6. State and storage (everything is per-browser; nothing user-side lives on a server)

**zustand store (`lib/store.ts`)**
- `step` (1|2|3), `audio` (LoadedAudio: mediaId, name, blob, buffer, duration, peaks, envelope)
- `segments`, `scenes`, `ai` (AiPlan), `projectId`, `outputs` (RenderOutput[]: id, video, url, cover, coverUrl, length), `rendering`
- `media`, `trayOpen`
- `settings`: username `osho.reframed`, logoSrc `/brand/dp.png`, showWatermark true, captions true, progressBar false, music true, musicVolume 0.35
- `autopilot`: `{code, stage: fetch|scenes|images|render, label, queue}`
- Leftovers: `view` (always `"advanced"` now) and `slots` (always empty). See §12.

| Storage | Content |
|---|---|
| IndexedDB `osho-reframed-ecosystem` → `media` | audio MP3s + rendered videos (Media Tray) |
| `ore.settings` | the settings above |
| `ore.logo` | custom watermark logo (320×320 PNG data URL); absent = default DP |
| `ore.username` | saved @username |
| `ore.projects` | saved projects (max 30) |
| `ore.calendar` | linked page + reel list + perDay/start/order |
| `ore.calendar.done` | per-reel result `{at, ok, error?, fails?, captions?}` (no-repeat memory) |
| `ore.results` | finished reels shown on the final page: `{code, at, title, manual?, videos[{id, mediaId, length}], captions, downloaded, cleaned?}`. Manual renders use code `manual-…` and are never written to the calendar. |
| `ore.daily` | old daily counter (Home feature, dormant) |
| `ore.theme` | `light` / `dark` |
| `ore.hiddenEngines`, `ore.lastEngine` | link engine dropdown state |

Clearing site data in the browser wipes all of this.

---

## 7. Visual system (keep these rules when changing the engine)

- The logical canvas is always **1080×1920**. `Renderer.draw` scales it to any 9:16 canvas.
- **The master** (`drawGuru` in `lib/engine/characters.ts`) is an original 2D painted wise master in the spiritual-talk style. It is not a likeness of any real person's photo.
  - Tall bald dome head (radial skin gradient, crown shine, cool moon rim light, forehead lines).
  - Thick silver eyebrows that rise outward and lift with emphasis.
  - Large luminous almond eyes (dark iris, two highlights), with blinking.
  - Long nose, a thick drooping white moustache, and a **full, rounded, wavy white beard** to the chest, painted with ~70 strands.
  - Soft white side hair from the temples into the beard.
  - **Wine robe** (`ROBE #7a2633`, light `#a3404d`, shade `#4a141e`) with a cream inner V-neck and gold embroidered lapels and cuffs.
  - Palette constants sit at the top of `characters.ts`: SKIN `#c8916b`, BEARD `#f7f5f0`, GOLD `#d9a441`.
  - Arms use IK, and hands have poses for the gestures `explain, point, mudra, offer, heart, bless, open`. The mouth opens with the loudness envelope (lip-sync).
- **The disciples scene** shows the master from behind, over the shoulder (`masterBack` in `scenes.ts`): wine robe, bald head and white side hair with a warm diya rim light. Do **not** use the black `silhouette` mode for big foreground figures; it looked like a black blob.
- **The banyan tree** (`banyan` in `scenes.ts`) has aerial roots, a trunk with bark lines, and canopy clusters with leaf texture and a scalloped leafy edge, so it never looks like plain circles.
- **Scene kinds (24)**: `wide, guru, gesture, disciples, walk, cosmos, river, ocean, lotus, seed, cage, birds, mirror, diya, mountain, thief, king, village, woman, child, love, moon, sunrise, rain`. Their meanings are in `SCENE_INFO` (`lib/types.ts`) and are also sent to the AI Director.
- **Cameras:** `pushIn, pullOut, panLeft, panRight, rise, drift`. **Transitions:** `cut, fade, flash, zoom` (0.35 s). The video fades in from black over 0.6 s.
- **Safe zones** (the platform UI covers the right side and bottom):
  - Watermark at top-left: `y=190`, a round DP plus `@username` in bold white with a shadow.
  - Subtitles centred at `y=1470`, bold on a rounded dark plate. The current word is gold `#f2c14e`, spoken words are white, upcoming words are 78% white. At most 28 chars / 6 words per group.
  - Hook: first ~2.8 s, extra-bold, centred at `y=560`. First line gold, the rest white.
  - Optional 8 px progress bar at the very top.
- **End card (2.5 s):** the background darkens 84%, a large pulsing DP, `@username`, and "Follow for daily wisdom". The watermark is hidden during it.
- **Adding a scene kind:**
  1. Add the id to `SCENE_KINDS`.
  2. Add an entry to `SCENE_INFO`.
  3. Write a painter in `scenes.ts`.
  4. Add a `case` in `drawSceneKind`.
  5. (Optional) Add keywords in `planner.ts` and a camera base in `sceneBase`.
- **Colours:** `mix()` returns `rgb(…)` strings, and `rgba()` accepts both `#hex` and `rgb(…)` (the scene palettes `pal()` are rgb strings).

---

## 8. Captions (`lib/captions.ts`)

- Captions are generated from the video's actual content (transcript + AI plan), not random text. Every caption box has a copy-icon button.
- **YouTube:** ≤ **100 characters including hashtags** (the Shorts title).
- **Instagram:** ≤ 2200. **Facebook:** kept short (≤ 600).
- **Hashtags:** 5, placed in the same box as the caption. `cleanTag` keeps Devanagari matras (`\p{M}`), so Hindi hashtags aren't broken.

---

## 9. Transcription choices (`StepScenes` + `lib/transcribe.ts`)

1. **⚡ Cloud Best**: Groq `whisper-large-v3` via `/api/transcribe`.
   - Needs `GROQ_API_KEY`; optional `GROQ_MODEL`.
   - The browser uploads a 16 kHz mono ~48 kbps MP3 (~360 KB per minute), and 1 minute of audio takes ~2–5 s.
   - Vercel's request body limit is ~4.5 MB, so roughly 12 minutes of audio at most.
2. **🚀 GPU Best**: `whisper-large-v3-turbo` on WebGPU. ~800 MB download once, then it is cached.
3. **Balanced**: `whisper-small` (WebGPU, or multi-threaded WASM).
4. **Fast**: `whisper-base`.
- "Bina transcription ke scenes banao" plans scenes without text. Useful for testing.

---

## 10. Run, build, deploy

```bash
npm install
npm run dev        # http://localhost:3000
npx tsc --noEmit   # type check
npm run build      # must pass before pushing
```

**Deploy:** push to `main` on GitHub. Vercel builds and publishes automatically (~1 min). Live URL: https://osho-reframed-ecosystem.vercel.app

**Vercel CLI** (optional, on the owner's PC, logged in as `paneermasala43`):
```bash
vercel env ls production                 # list env var NAMES (values stay hidden)
vercel ls osho-reframed-ecosystem --prod # recent production deployments
vercel redeploy <deployment-url> --target production   # needed after changing env vars
```
After linking, the project folder has `.vercel/` and `.env.local`. Both are git-ignored. **Never commit them.**

**Environment variables** (Vercel → Project → Settings → Environment Variables; redeploy after any change; the owner enters values, never an AI):

| Var | Effect | Where it comes from |
|---|---|---|
| `IG_SESSIONID` (+ optional `IG_DS_USER_ID`, `IG_CSRFTOKEN`) | enables Reel link → MP3 and session-based profile listing | spare Instagram account → instagram.com in Chrome → F12 → Application → Cookies → `sessionid` value |
| `GROQ_API_KEY` (+`GROQ_MODEL`) | Cloud Best transcription | console.groq.com (free) |
| `GEMINI_API_KEY` (+`GEMINI_MODEL`, default `gemini-2.5-flash`) | AI Director uses Gemini | aistudio.google.com (free) |
| `META_ACCESS_TOKEN`, `META_IG_USER_ID` | official Graph API "Business Discovery": calendar loads any Business/Creator page by username | Meta developer app (see §11) |
| `COBALT_API_URL` (+`COBALT_API_KEY`) | optional self-hosted cobalt link engine | own cobalt instance |
| `DIRECTOR_SERVER_POLLINATIONS=1` | also try Pollinations server-side | — |

Currently set on Vercel (Production): `IG_SESSIONID`, `GROQ_API_KEY`.

**Instagram session care:**
- Use a **spare** account, never the main page account.
- Don't log that account out in the browser the cookie came from; logging out kills the session.
- If link → MP3 starts saying "session expire/logout", copy a fresh `sessionid`, edit the value in Vercel, **Save**, and redeploy.
- Never try to bypass Instagram rate limits or blocks.

---

## 11. Loading a page's reels by username (Content Calendar)

- **A. Official Graph API (best).**
  1. Make an Instagram account Professional and link it to a Facebook Page.
  2. Create a Meta app (type Business).
  3. In Graph API Explorer, generate a user token with `instagram_basic, pages_show_list, pages_read_engagement, business_management`.
  4. Extend it to a long-lived token (~60 days).
  5. Run `me/accounts?fields=name,instagram_business_account` and take the `instagram_business_account.id`.
  6. Set `META_ACCESS_TOKEN` + `META_IG_USER_ID` and redeploy.

  The limit is 200 calls per hour.
- **B. 📌 1-click bookmark** (`lib/bookmarklet.ts`):
  1. The user opens the profile on instagram.com in their own logged-in browser and taps the bookmark.
  2. It reads the reels with the page's own session (1.2 s between pages, max 40 pages).
  3. It opens the tool at `<tool origin>/#ore-links=username:code1,code2,…`.

  The tool origin comes from `location.origin`, so a bookmark made on the Vercel site points to Vercel. **Make the bookmark again after the domain changes.**
- **C. Paste-links box**: paste reel links directly (last resort).

---

## 12. Dormant / leftover code (safe to delete in a cleanup, but check first)

- `lib/aiImages.ts`: the old Pollinations AI-painting feature. The owner rejected AI paintings. Nothing calls it.
- The `imageSlots` path in `render.ts` / `project.ts` / `types.ts` is always empty now.
- `lib/store.ts`: `view`/`setView` (always `"advanced"`) and `slots`/`setSlots`. The autopilot stage `"images"` is never set any more.
- `lib/results.ts`: `todaysReels()` and the `ore.daily` key come from the removed simple Home screen.
- `netlify.toml`: unused since the move to Vercel.

---

## 13. Owner's decisions — do not undo these without asking

1. Keep the **classic 3-step UI**. The owner rejected the simplified one-click Home.
2. Use **drawn 2D animated scenes with the painted master**, not AI-generated paintings.
3. **Full-length videos**: no random cuts. YT up to 3 min, FB up to 90 s with a sentence-end cut. Every video gets a player and slider.
4. The **watermark DP must always show**, and the logo is awaited before rendering.
5. **Captions** follow the video's content, respect platform limits (YT ≤ 100 incl. hashtags), put 5 hashtags in the same box, and have a copy button.
6. **Light/dark toggle** in the header.
7. **Final page shows all of the day's reels together**: numbered groups, newest on top, each with its 3 videos and captions under them. Nothing has to be fetched from the Media Tray.
8. **Auto-delete** a file from the tool after it is downloaded. 2 new reels per day; **never repeat** a made reel. Failed reels don't count; they get retries (max 3).
9. **One linked page** stays until "Unlink page" is pressed; accidental replacement is blocked.
10. **Security:** no secrets in code, docs, commits or chat. The owner enters keys in the dashboard. Don't bypass Instagram limits.

---

## 14. Rules for an AI/developer changing this project

1. Read `AGENTS.md` and the relevant `node_modules/next/dist/docs/` page before using a Next.js API.
2. Run `npx tsc --noEmit` and `npm run build` before every push. Both must pass.
3. Keep UI text in the same Hinglish tone, and keep messages actionable (say what to press or where).
4. Don't add `export const runtime` / `dynamic` to routes (breaks the build with cacheComponents).
5. Import `mediabunny` statically.
6. Test visual changes on a real render: the canvas engine is code-drawn, so look at frames, not just the type check.
7. Rendering needs desktop Chrome or Edge (WebCodecs), and the tab must stay open during a render.
8. Never commit `.env*`, `.vercel/`, cookies or tokens. `.gitignore` already covers `.env*` and `.vercel`.
9. If Instagram changes its web API again, add a new fallback in `viaSession()` and keep the non-secret diagnostics in the error.

---

## 15. Known limits

- Rendering needs a desktop Chromium browser. Firefox and Safari support for WebCodecs varies.
- A 1-minute audio takes ~1–3 min to render per platform on a typical laptop.
- The free Pollinations endpoint can be slow or rate-limited. The "Apne AI se" copy-paste mode always works.
- Instagram can expire or block the session at any time. File upload always works as the fallback.
- Vercel Hobby: functions can run up to 26 s here (`maxDuration`), and request bodies are limited to ~4.5 MB.
