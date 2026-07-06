# Free Animated Video Pipeline — Complete Step-by-Step Guide + AI Master Prompt

**Goal:** Turn any topic into a fully animated, narrated MP4 (Shorts 9:16 or landscape 16:9) using **only free tools** — your Google AI Studio free tier, open-source Python libraries, and local FFmpeg. No paid subscriptions, no watermarks, no per-video cost.

This document has two parts:
- **Part A** — the human-readable step-by-step guide (understand the pipeline before you automate it)
- **Part B** — the copy-paste Master Prompt to feed your AI agent (Antigravity / Claude / Gemini) to build the whole thing

---

# PART A — THE STEP-BY-STEP GUIDE

## Step 0 — One-time environment setup (30 min)

```bash
# Python 3.11+ environment
pip install edge-tts moviepy pillow requests rembg faster-whisper google-genai

# FFmpeg (the actual animation engine)
# Windows: winget install ffmpeg   |   Mac: brew install ffmpeg   |   Linux: apt install ffmpeg
```

API keys needed (all free):
| Key | Where | Cost |
|---|---|---|
| `GOOGLE_API_KEY` | aistudio.google.com → API Keys | Free tier |
| None | Pollinations.ai | No key at all |
| None | edge-tts | No key at all |

Your verified free-tier budgets (from your AI Studio dashboard):
- **Text/scripting:** Gemini 3.1 Flash Lite → 15 RPM / 500 RPD (workhorse); Gemini 3/3.5/2.5 Flash → 5 RPM / 20 RPD each
- **Images:** Imagen 4 Ultra + Generate + Fast → **75 images/day pooled**; Pollinations.ai → unlimited overflow
- **TTS:** edge-tts → unlimited (primary); Gemini TTS → 10 RPD (ignore for volume work)
- **Video models (Veo 3):** 0 on free tier → **all motion is synthesized locally with FFmpeg — that IS the trick**

---

## Step 1 — Script the video as structured JSON (Gemini)

Never ask the AI for "a script." Ask for a **machine-readable scene manifest**. One call to `gemini-3.1-flash-lite`:

```
Create a {duration}s animated video script on "{TOPIC}" in {language}.
Return ONLY valid JSON:
{
  "title": "...",
  "style_token": "one detailed reusable art-style sentence, e.g. '2D flat vector illustration, warm sunset palette, soft grain, cinematic rim lighting, consistent character design'",
  "characters": [{"id":"c1","description":"full visual description repeated verbatim in every prompt featuring them"}],
  "scenes": [
    {
      "id": 1,
      "narration": "max 22 words, spoken line",
      "visual_prompt": "detailed image prompt INCLUDING style_token and character descriptions verbatim",
      "animation": "one of: zoom_in | zoom_out | pan_left | pan_right | parallax | shake | pulse",
      "duration_s": 4
    }
  ]
}
Rules: 8–12 scenes, hook in scene 1 (curiosity gap), payoff in final scene, CTA line last.
```

**Why this matters:** the `style_token` + verbatim character descriptions are what give you *character consistency* across scenes without any paid tools.

## Step 2 — Generate the still frames (Imagen → Pollinations fallback)

For each scene, generate one image at target aspect ratio (1080×1920 for Shorts):

1. **Primary:** Imagen 4 Fast/Generate (save Ultra for hero frames) — burns from your 75/day pool
2. **Overflow/fallback:** Pollinations — `https://image.pollinations.ai/prompt/{urlencoded_prompt}?width=1080&height=1920&seed=42&nologo=true`
   - **Fix the `seed`** per project → dramatically improves cross-scene consistency on Pollinations
3. Save as `assets/scene_{id}.png`

**Consistency tricks (free, no LoRA needed):**
- Same style_token in every prompt, word-for-word
- Same seed (Pollinations) or same model variant (Imagen) for the whole project
- Describe characters by fixed attributes ("a 30-year-old man with round glasses, navy kurta, short black beard") — never "the same man as before" (models have no memory)

## Step 3 — Turn stills into ANIMATION (the free secret sauce)

This is where "slideshow" becomes "animated video." Four techniques, all local, all free, ranked by effort:

### 3a. Ken Burns motion (zero extra work) — FFmpeg `zoompan`
```bash
ffmpeg -loop 1 -i scene_1.png -vf "zoompan=z='min(zoom+0.0015,1.3)':d=125:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30" -t 4 -pix_fmt yuv420p clip_1.mp4
```
Vary direction per scene (zoom in / out / pan L / pan R from the JSON `animation` field). Alternating directions is what makes it feel edited, not templated.

### 3b. 2.5D Parallax (the "wow" upgrade, ~1 extra sec/scene)
1. `rembg` strips the background → foreground PNG with alpha
2. Inpaint/blur the background plate (Pillow gaussian blur is enough)
3. moviepy: move background slowly left, foreground slightly right + scale 1.05 → depth illusion
Use on 2–3 hero scenes per video, not all — contrast sells the effect.

### 3c. Sprite-swap character animation (true "cartoon" feel)
For each character generate **3–4 pose variants** with identical prompt + one changed clause ("arms crossed" / "pointing forward" / "hands raised"). Cut between poses every 1.5–2s on their scenes. Costs 3 extra images per character but makes characters feel alive. Add a blink: darken/close the eye region for 2 frames every ~3 s (Pillow crop-paste).

### 3d. Overlay effects (free polish)
- Animated captions (see Step 5) are themselves motion
- Particle/dust/light-leak overlay MP4s (free from Pixabay/Videezy) composited at 15% opacity with `blend=screen`
- Slow constant 2% scale drift on EVERY clip so nothing is ever fully static

## Step 4 — Voiceover (edge-tts, unlimited, free)

```python
import edge_tts, asyncio
async def speak(text, path, voice="hi-IN-MadhurNeural"):
    await edge_tts.Communicate(text, voice, rate="+8%").save(path)
```
- Hindi: `hi-IN-MadhurNeural` (male), `hi-IN-SwaraNeural` (female)
- English-India: `en-IN-PrabhatNeural`, `en-IN-NeerjaNeural`
- One audio file **per scene** → scene clip duration = audio duration + 0.4s padding. This auto-syncs everything.

## Step 5 — Word-level animated captions (retention engine)

Run `faster-whisper` (free, local) on each scene's audio with `word_timestamps=True` → render karaoke-style captions:
- Current word pops to 110% scale in accent color, others white
- 2–3 words per line, bottom-center third, heavy font (Montserrat ExtraBold), black stroke
- Render via moviepy `TextClip` or burn with FFmpeg ASS subtitles
This single feature is the biggest free retention lever on Shorts.

## Step 6 — Music + assembly (FFmpeg)

1. Background music: YouTube Audio Library or Pixabay Music (free, safe for monetization). Duck it −16 dB under narration (`sidechaincompress` or simple volume).
2. Concat scene clips with 0.25s crossfades (`xfade`)
3. Mix: narration (0 dB) + music (−16 dB)
4. Export: H.264, CRF 20, `-pix_fmt yuv420p`, AAC 192k
5. Thumbnail: extract the hook frame → `ffmpeg -ss 0.5 -i final.mp4 -frames:v 1 thumb.png`

**Total marginal cost per video: ₹0. Daily capacity: ~7 videos on Imagen quality, unlimited on Pollinations.**

---

# PART B — MASTER PROMPT (copy-paste to your AI agent)

```
Act as a Senior Python Media-Pipeline Engineer. Build a complete, runnable, fully FREE
automated Animated Video Generator as a single Python project. No paid APIs, no watermarked
services, no GPU requirement. Target output: 1080x1920 30fps MP4 Shorts (configurable to 16:9).

HARD CONSTRAINTS (my verified free-tier limits — never exceed, never call unavailable models):
- Text: gemini-3.1-flash-lite (15 RPM / 500 RPD) primary; gemini-3-flash, gemini-3.5-flash,
  gemini-2.5-flash (5 RPM / 20 RPD each) as fallbacks, in that order.
- Images: Imagen 4 pooled budget of 75/day (imagen-4-fast-generate -> imagen-4-generate ->
  imagen-4-ultra-generate for hero frames only). When pool is exhausted, automatically fall
  back to Pollinations.ai (https://image.pollinations.ai/prompt/{prompt}?width=W&height=H
  &seed=PROJECT_SEED&nologo=true) with a fixed per-project seed for consistency.
- TTS: edge-tts ONLY (unlimited, free). Default voices hi-IN-MadhurNeural / en-IN-NeerjaNeural,
  selectable via config.
- Video models: NONE (Veo is 0 on my tier). ALL motion must be synthesized locally.
- Captions: faster-whisper (local) with word_timestamps=True.
- Assembly: FFmpeg via subprocess + moviepy.

PIPELINE STAGES (each a separate module, each resumable):
1. script_generator.py — one Gemini call returns strict JSON: title, style_token, characters[]
   (with verbatim-reusable visual descriptions), scenes[] each with {id, narration <=22 words,
   visual_prompt (embeds style_token + character descriptions verbatim), animation type
   (zoom_in|zoom_out|pan_left|pan_right|parallax|sprite|shake), duration_s}. Validate with
   pydantic; retry once with error feedback on invalid JSON; fall back down the model chain
   on 429 with exponential backoff (2s/4s/8s, honor Retry-After).
2. image_generator.py — per-scene image at target resolution. Imagen pool counter persisted
   in SQLite (resets midnight US-Pacific). Log which provider produced each asset.
3. animator.py — converts each still into a motion clip:
   a) zoompan Ken Burns implementation with per-scene direction from JSON,
   b) parallax mode: rembg foreground extraction + blurred background plate + differential
      layer motion in moviepy,
   c) sprite mode: request 3 pose-variant images for scenes flagged 'sprite', cut between
      poses every 1.5-2s, plus procedural blink (2-frame eye-region darkening every ~3s),
   d) universal 2% slow scale drift so no frame is ever static.
4. voice_generator.py — edge-tts per scene; scene clip duration = audio duration + 0.4s.
5. caption_burner.py — faster-whisper word timestamps -> karaoke captions (active word 110%
   scale, accent color, 2-3 words/line, ExtraBold, black stroke, bottom third) burned via
   ASS subtitles or moviepy TextClips.
6. composer.py — xfade concat (0.25s), background music from a local /music folder ducked
   -16dB under narration, H.264 CRF20 yuv420p AAC192k export, hook-frame thumbnail extraction.
7. cli.py — `python cli.py --topic "..." --language hindi --scenes 10 --style cinematic`
   runs end-to-end; `--resume PROJECT_ID` re-enters at the first incomplete stage;
   `--regenerate-scene 4 --stage image` redoes a single artifact without touching others.

STATE: one project.json per run tracking every artifact path, provider used, and stage status.
Nothing is ever regenerated unless explicitly requested. All API calls go through one
rate_limiter.py (token bucket RPM + persisted RPD counters + fallback chains + circuit breaker).

DELIVERABLES: full directory tree, complete runnable code for every module (no stubs, no TODOs),
requirements.txt, README with install steps (FFmpeg included) and one worked example command,
and a config.yaml holding all model names, limits, voices, and style presets.
```

---

## Quick reference — which animation technique when

| Video type | Technique mix |
|---|---|
| History / storytelling | Ken Burns 70% + parallax on 2-3 hero scenes |
| Explainer / educational | Sprite characters + zoom cuts + heavy captions |
| Top-5 / ranking | Fast zoom_in per item + pulse on reveal |
| Motivational / quotes | Slow parallax + drift + big kinetic captions |

## Upgrade path (still free) when you outgrow this
- **AnimateDiff / Stable Video Diffusion** on free Google Colab GPU — true generated motion, ~2-4s clips, slow but free
- **Remotion** (React-based programmatic video) — since you know React, this gives After-Effects-grade motion graphics as code, rendered locally, completely free
- **Blender** Python scripting — 3D camera moves through 2.5D scenes
