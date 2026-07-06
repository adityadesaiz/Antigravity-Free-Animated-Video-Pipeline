# AI Video Generation Pipeline — Antigravity Master Prompt (v2)

**Rewritten to match your verified Google AI Studio free-tier limits (as of Jul 2026) with wait-and-fallback orchestration.**

---

## Key changes vs. v1

| Issue in v1 | Correction in v2 |
|---|---|
| Veo 3 for video | Veo 3 Generate/Fast/Lite are **0 RPD on free tier**. Replaced with FFmpeg motion synthesis (Ken Burns zoom/pan/parallax); Veo kept as a config-gated future provider. |
| Gemini TTS as primary voice | Gemini 2.5/3.1 Flash TTS are **3 RPM / 10 RPD each** — too small. Primary is now **edge-tts** (free, unlimited, Hindi voices); Gemini TTS demoted to premium fallback. |
| "Claude Pro license" for API | Claude Pro does not include API access. Claude is now **optional, gated on `ANTHROPIC_API_KEY`**, with a Gemini scripting fallback chain. |
| Vague rate-limit handling | Explicit per-model RPM/RPD budget table + centralized ModelRouter with wait → retry → fallback → circuit-breaker logic. |
| Imagen 4 Ultra only (25 RPD) | Pooled across **Ultra → Generate → Fast = 75 images/day**, then Pollinations.ai (free) as overflow. |

---

## The Master Prompt (copy-paste below into Antigravity Agent Manager)

```
Act as an Elite Full-Stack AI Engineer and Enterprise Solutions Architect. Build a complete, modular, production-quality AI Video Generation Pipeline using Python 3.12 (FastAPI) for the backend and React + Tailwind CSS for the frontend dashboard.

The pipeline turns a topic string into a finished narrated MP4 (YouTube Shorts / Reels format, 9:16, ~30–60s) through six stages: Research → Script → Images → Motion → Audio → Assembly.

═══════════════════════════════════════════
SECTION 1 — MODEL ROUTING TABLE (HARD CONSTRAINTS)
═══════════════════════════════════════════
I am on the Google AI Studio FREE tier. These are my EXACT limits. The application must never route a call to a model outside this table, and must never exceed these budgets.

TEXT MODELS (available):
- gemini-3.1-flash-lite ......... 15 RPM | 250K TPM | 500 RPD   ← workhorse/coordinator
- gemini-3-flash ................  5 RPM | 250K TPM |  20 RPD
- gemini-3.5-flash ..............  5 RPM | 250K TPM |  20 RPD
- gemini-2.5-flash ..............  5 RPM | 250K TPM |  20 RPD   ← supports Search Grounding (1.5K RPD grounding quota)
- gemini-2.5-flash-lite ......... 10 RPM | 250K TPM |  20 RPD   ← supports Search Grounding
- gemma-4-26b / gemma-4-31b ..... 15 RPM | unlimited TPM | 1.5K RPD  ← last-resort text fallback (no grounding, no tools)
- gemini-embedding-2 ............ 100 RPM | 30K TPM | 1K RPD    ← caching/dedup only

IMAGE MODELS (available, RPD only — no RPM):
- imagen-4-ultra-generate ....... 25 RPD
- imagen-4-generate ............. 25 RPD
- imagen-4-fast-generate ........ 25 RPD
(Total Imagen budget: 75 images/day pooled across the three variants.)

TTS MODELS (available but tiny — treat as scarce):
- gemini-3.1-flash-tts ..........  3 RPM | 10K TPM | 10 RPD
- gemini-2.5-flash-tts ..........  3 RPM | 10K TPM | 10 RPD

UNAVAILABLE ON MY TIER (0 RPM / 0 RPD — NEVER call as primary):
- Veo 3 Generate / Fast / Lite (all video models)
- Gemini 2.5 Pro, Gemini 3.1 Pro, Gemini 2 Flash
- Nano Banana / Nano Banana Pro / Nano Banana 2 (all Gemini image models)
- Lyria 3 (music), Deep Research Pro, Computer Use Preview

EXTERNAL FREE TOOLS (no Google quota consumed):
- edge-tts (Python lib, Microsoft Edge neural voices) — unlimited, supports Hindi (hi-IN-MadhurNeural, hi-IN-SwaraNeural) and English (en-US-ChristopherNeural, en-IN-NeerjaNeural)
- Pollinations.ai image API (https://image.pollinations.ai/prompt/{prompt}) — free, no key, use as image overflow
- FFmpeg — local, unlimited: motion synthesis, stitching, encoding

OPTIONAL PAID (config-gated, only if env key present):
- Anthropic Claude API (claude-sonnet-4-6) via ANTHROPIC_API_KEY — note: this requires API credits, which are separate from a Claude Pro chat subscription. If the key is absent, the pipeline must silently use the Gemini scripting chain instead.
- Veo 3 (VEO_ENABLED=false by default) — scaffold the provider class but leave it disabled.

═══════════════════════════════════════════
SECTION 2 — PIPELINE STAGE ROUTING (PRIMARY → FALLBACK CHAINS)
═══════════════════════════════════════════
1. RESEARCH (grounded facts on the topic):
   PRIMARY:  gemini-2.5-flash + Google Search Grounding
   FALLBACK: gemini-2.5-flash-lite + Search Grounding → gemini-3.1-flash-lite (ungrounded, prompt it to state facts conservatively and flag uncertainty)
   Output: structured JSON — {facts[], timeline[], key_figures[], hooks[]}

2. SCRIPTING & IMAGE-PROMPT GENERATION:
   PRIMARY:  claude-sonnet-4-6 (only if ANTHROPIC_API_KEY set)
   FALLBACK: gemini-3-flash → gemini-3.5-flash → gemini-3.1-flash-lite → gemma-4-31b
   Task: dramatic voiceover script (English + Hindi supported, selectable), split into N scenes (default 8–12), each with narration text (max ~25 words) + one hyper-detailed cinematic image prompt with a shared style token for visual consistency across scenes.
   Output: strict JSON schema {scenes: [{id, narration, image_prompt, duration_s}], style_token, language}

3. IMAGE GENERATION (one image per scene):
   PRIMARY:  imagen-4-ultra-generate
   FALLBACK: imagen-4-generate → imagen-4-fast-generate → Pollinations.ai
   Budget logic: track a pooled Imagen daily counter (75). If a job needs more images than remaining budget, route the overflow to Pollinations.ai rather than failing.

4. MOTION SYNTHESIS (video from stills):
   PRIMARY:  FFmpeg zoompan filter — per-scene Ken Burns effects (slow zoom-in, zoom-out, pan left/right chosen per scene index), 1080x1920, 30fps, 3–5s per scene, subtle ease-in-out.
   OPTIONAL: veo-3-generate provider class, fully implemented but disabled behind VEO_ENABLED flag with its own quota entry (currently 0).

5. VOICE SYNTHESIS:
   PRIMARY:  edge-tts (free, unlimited) — voice selectable per project; default hi-IN-MadhurNeural for Hindi, en-US-ChristopherNeural for English; generate per-scene audio files with word-level timing metadata where available.
   FALLBACK/PREMIUM: gemini-3.1-flash-tts → gemini-2.5-flash-tts (respect 3 RPM / 10 RPD; only used when user explicitly selects "Gemini voice" in UI).

6. ASSEMBLY (FFmpeg):
   Concat scene clips → overlay per-scene audio with crossfades → optional burned-in captions (drawtext or ASS subtitles from narration text) → background music track slot (user-uploaded file, ducked -18dB under narration) → final H.264 MP4 + thumbnail extraction.

═══════════════════════════════════════════
SECTION 3 — RATE LIMIT & FALLBACK ENGINE (CORE REQUIREMENT)
═══════════════════════════════════════════
Implement a centralized ModelRouter class that ALL model calls pass through. No service may call an SDK directly.

Requirements:
a) QUOTA REGISTRY: a single quotas.yaml declaring every model's RPM, TPM, RPD from Section 1. Runtime counters persisted in SQLite (survive restarts). RPD counters reset at midnight US-Pacific (Google's quota reset time), not local midnight.
b) RPM CONTROL: token-bucket limiter per model. If the bucket is empty, WAIT (async sleep until next token) rather than fail — up to a configurable max_wait (default 90s for text, 300s for media).
c) 429/RESOURCE_EXHAUSTED HANDLING: honor Retry-After header if present; otherwise exponential backoff with jitter (2s, 4s, 8s; max 3 attempts) on the SAME model, then FALL BACK to the next model in the stage's chain.
d) RPD CIRCUIT BREAKER: when a model's daily counter hits its RPD, mark it EXHAUSTED until reset and skip it in all chains for the rest of the day. Surface this in the UI (e.g., "Imagen Ultra: 25/25 used — falling back to Imagen Generate").
e) CHAIN EXHAUSTION: if every model in a chain is exhausted, pause the job in a RESUMABLE state with a human-readable reason and the earliest time a model becomes available again. Never lose completed work.
f) TPM AWARENESS: estimate tokens before dispatch (chars/4 heuristic); if a single request would exceed TPM, chunk the input.
g) OBSERVABILITY: every routed call logged with model, latency, tokens, retry count, fallback depth; expose /api/quota endpoint returning live remaining budgets for the dashboard.

═══════════════════════════════════════════
SECTION 4 — APPLICATION ARCHITECTURE
═══════════════════════════════════════════
BACKEND (Python 3.12, FastAPI, fully async):
- Async endpoints per stage: POST /api/projects, POST /api/projects/{id}/research, /script, /images, /motion, /audio, /assemble, plus POST /api/projects/{id}/run for full-pipeline execution.
- Job queue: in-memory asyncio.Queue with worker pool by default; Redis/Celery adapters behind an interface so it can be swapped later without code changes. Long-running media tasks must never block the event loop (run FFmpeg via asyncio.create_subprocess_exec).
- STATE PERSISTENCE: a single project.json state document per project (SQLite-backed) tracking every artifact — research JSON, script JSON, per-scene image paths + provider used, per-scene clip paths, per-scene audio paths, final MP4. Any individual scene's image, motion, or audio can be regenerated in isolation without re-running other stages.
- Config via .env: GOOGLE_API_KEY (required), ANTHROPIC_API_KEY (optional), VEO_ENABLED, DEFAULT_LANGUAGE, DEFAULT_VOICE, SCENE_COUNT.

Directory structure:
backend/
  main.py
  config.py
  quotas.yaml
  core/model_router.py        # rate limiter + fallback engine
  core/state_store.py         # project state persistence
  core/job_queue.py
  services/research_service.py    # Gemini + Search Grounding
  services/script_service.py      # Claude-or-Gemini chain
  services/image_service.py       # Imagen pool + Pollinations overflow
  services/motion_service.py      # FFmpeg zoompan (+ dormant Veo provider)
  services/tts_service.py         # edge-tts primary, Gemini TTS premium
  services/assembly_service.py    # FFmpeg composer
  providers/                      # one thin client per external API
frontend/
  src/components/PipelineTimeline.jsx     # horizontal stage wizard with live status
  src/components/QuotaMeter.jsx           # live RPM/RPD budget bars per model
  src/components/SceneEditor.jsx          # split-screen: image preview | script editor
  src/components/VoiceSelector.jsx        # edge-tts + Gemini voice picker with preview
  src/components/AssetPreviewGrid.jsx
  src/components/FinalVideoPanel.jsx      # player + download

FRONTEND (React + Tailwind):
- Horizontal timeline wizard showing per-stage status: Queued → Running → Waiting (rate limit, with countdown) → Fallback active (show which model) → Complete → Failed (resumable).
- Split-screen scene editor: left = generated image with "Regenerate (uses 1 of N remaining Imagen credits)" button; right = editable narration text with "Re-voice this scene" button.
- Quota dashboard strip showing live remaining RPD per model, pulled from /api/quota, so I always know how many images/TTS calls remain today.
- Language toggle (English/Hindi) and voice dropdown with 3-second preview.
- Download button for final MP4 and per-scene assets.

═══════════════════════════════════════════
SECTION 5 — DELIVERABLES
═══════════════════════════════════════════
Generate: the full directory tree; all backend modules listed above with complete, runnable code (not stubs) — especially model_router.py with the token-bucket, backoff, fallback-chain, and circuit-breaker logic fully implemented; quotas.yaml pre-filled with the exact limits from Section 1; the FFmpeg zoompan and assembly commands fully written; all listed React components; a requirements.txt / package.json; and a README with setup steps (including FFmpeg + edge-tts installation) and a worked example generating a 10-scene Hindi short on a historical topic.
```

---

## Daily capacity reality-check (what one day of free tier buys you)

| Resource | Budget | ≈ Videos/day (10-scene) |
|---|---|---|
| Imagen pool | 75 images | ~7 videos on Imagen, unlimited overflow via Pollinations |
| Research (grounded 2.5 Flash) | 20 RPD | 20 topics |
| Scripting (Gemini chain, no Claude key) | 20+20+500 RPD | effectively unbounded for this use |
| edge-tts | unlimited | unbounded |
| Gemini TTS (if selected) | 20 RPD total | 2 videos max — hence edge-tts as default |
| Motion + assembly (FFmpeg) | local | unbounded |

**Practical ceiling: ~7 high-quality videos/day fully on-quota, degrading gracefully to Pollinations images beyond that.**
