# AI Video Generation Pipeline (YouTube Shorts / Reels)

A complete, modular, and production-quality AI Video Generation Pipeline that turns a topic into a finished, narrated 9:16 MP4 video (~30-60s) through 6 distinct stages. Styled using a sleek, premium dark-mode interface in React + Tailwind CSS with a resilient FastAPI backend supporting automatic rate-limit throttling and API failovers.

---

## Architecture Overview

```mermaid
graph TD
    A[Topic Input] --> B[Research Stage]
    B -->|Grounded Facts JSON| C[Scripting Stage]
    C -->|Scene Scripts & Prompts| D[Image Stage]
    D -->|Scene Images| E[Motion Stage]
    E -->|Ken Burns Video Clips| F[Audio Stage]
    F -->|Synthesized TTS Audio| G[Assembly Stage]
    G -->|Subtitles, Audio Mix & Render| H[Final MP4 Output]
```

### Fallback Routing Table

All stages end in a **free, keyless provider**, so the pipeline produces a finished video even with no API keys configured. Gemini models are skipped automatically when `GOOGLE_API_KEY` is not set.

1. **Research**: `gemini-2.5-flash` + Search Grounding ➡️ `gemini-2.5-flash-lite` ➡️ `gemini-2.0-flash` ➡️ `Pollinations.ai` text (free, no key) ➡️ offline topic stub
2. **Scripting**: Claude Sonnet 5 (if `ANTHROPIC_API_KEY` present) ➡️ `gemini-2.5-flash` ➡️ `gemini-2.5-flash-lite` ➡️ `gemma-3-27b-it` ➡️ `Pollinations.ai` text ➡️ offline template script
3. **Images**: `gemini-2.5-flash-image` (free tier, 100/day) ➡️ `Pollinations.ai` (free, no key, unlimited overflow)
4. **Motion**: FFmpeg Ken Burns zoom/pan engine (zoom_in, zoom_out, pan_left, pan_right) + local parallax (rembg + moviepy) — fully local and free
5. **Voice (TTS)**: `edge-tts` (neural, free, word timings) ➡️ `gemini-2.5-flash-preview-tts` ➡️ `gTTS` (free)

---

## Directory Structure

```
├── backend/
│   ├── main.py                 # FastAPI endpoints & static file serving
│   ├── config.py               # Path configurations & stage routings
│   ├── quotas.yaml             # API Studio tier rate limits definition
│   ├── core/
│   │   ├── model_router.py     # Token-bucket rate limiter, backoff, failovers
│   │   ├── state_store.py      # SQLite manager for project state & quota telemetry
│   │   └── job_queue.py        # Background task queue & worker pool
│   └── services/
│       ├── research_service.py # Search-grounded facts gatherer
│       ├── script_service.py   # Narrative script & image prompt generator
│       ├── image_service.py    # Imagen pool & Pollinations overflow
│       ├── motion_service.py   # Ken Burns video compiler
│       ├── tts_service.py      # Voiceover synthesis
│       └── assembly_service.py # Subtitle burner & audio mixer
├── frontend/
│   ├── package.json
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   ├── src/
│   │   ├── App.jsx             # Main dashboard
│   │   ├── index.css           # Global CSS & scrollbar styling
│   │   └── components/
│   │       ├── PipelineTimeline.jsx # Stage wizard with live run status
│   │       ├── QuotaMeter.jsx       # Real-time quota progress bars
│   │       ├── SceneEditor.jsx      # Split-screen storyboard & script editor
│   │       ├── VoiceSelector.jsx    # Select voice actor and preview voice
│   │       └── FinalVideoPanel.jsx  # Final player & music uploader
└── README.md
```

---

## Setup & Installation

### Prerequisite: Install FFmpeg
Make sure `ffmpeg` and `ffprobe` are installed on your system and available in your shell `PATH`:

```bash
# macOS
brew install ffmpeg
```

### 1. Backend Setup
1. Navigate to the `backend/` directory:
   ```bash
   cd backend
   ```
2. Install Python requirements:
   ```bash
   pip3 install -r requirements.txt
   ```
3. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
   **All API keys are optional.** With no keys the pipeline runs entirely on free keyless tools (Pollinations.ai for text + images, edge-tts for voice, local FFmpeg for motion and assembly). Adding a free Google AI Studio `GOOGLE_API_KEY` improves research quality (search grounding) and image quality.

4. Start the FastAPI server:
   ```bash
   python3 main.py
   ```
   The backend server will run on `http://localhost:8000`.

### 2. Frontend Setup
1. Open a new terminal tab and navigate to the `frontend/` directory:
   ```bash
   cd frontend
   ```
2. Install npm dependencies:
   ```bash
   npm install
   ```
3. Launch the Vite React dev server:
   ```bash
   npm run dev
   ```
   Open `http://localhost:5173/` in your browser.

---

## Worked Example: 10-Scene Hindi Short on Historical Science

Let's generate a high-quality historical video about **"Aryabhata's calculation of the Earth's circumference"** in Hindi:

1. **Create Project**:
   - Click **Create Project** in the dashboard.
   - Enter Title: **Aryabhata Circumference**
   - Topic Prompt: **Explain how Aryabhata calculated the Earth's circumference accurately 1500 years ago using shadow observations and geometry.**
   - Language: Select **Hindi Script (हिंदी)**.
   - Scene Count: Select **10 Scenes (Standard)**.
   - Click **Create & Load**.

2. **Select Voice**:
   - In the **Audio & Voice Configuration** panel, select **Madhur (Hindi - Male)** or **Swara (Hindi - Female)**.
   - Click **Preview** to hear a 3-second sample of the voice.

3. **Run Pipeline**:
   - Click the **Run Full Pipeline** button in the dashboard.
   - The horizontal **Pipeline Timeline** will display the active stages as they run:
     - **Research**: Queries `gemini-2.5-flash` with Google Search enabled to fetch facts about Aryabhata's methodology.
     - **Scripting**: Claude or Gemini generates a chronological 10-scene script. The narration text is written in Hindi (Devanagari), and image prompts are generated in English, appended with a consistent style token.
     - **Images**: Generates 10 images. If you exceed the 75 Imagen pool, the pipeline seamlessly redirects the remaining scenes to Pollinations.ai.
     - **Motion**: FFmpeg zoompan compiles each image into a silent 9:16 portrait video.
     - **Audio**: Synthesizes edge-tts voiceover files for each scene and gathers word-level timing metadata.
     - **Assembly**: Compiles SRT, offsets timelines, burns subtitle captions directly into the video, ducks background music, and outputs the final MP4.

4. **Iterative Refinements (Scene Editor)**:
   - Browse the generated storyboard in the **Scene Editor** at the bottom.
   - Select a scene card to preview its image and listen to its specific voiceover.
   - To make edits:
     - Edit the script text in the textarea, click **Save Script text**, and click **Re-voice Scene** to regenerate the voiceover.
     - Click **Regenerate Image** to retry the visual with a new seed.
     - Click **Regenerate Motion** to re-compile the pan/zoom effect.

5. **Music Ducking & Rendering**:
   - Drag and drop an MP3 soundtrack in the **Background Music** panel.
   - The dashboard clears the old video. Click **Run Full Pipeline** to run the Assembly stage again, which mixes the soundtrack (ducked to -18dB) with the narration and burns captions back in.
   - Play the final MP4 directly in the dashboard player and click **Video MP4** to download.
