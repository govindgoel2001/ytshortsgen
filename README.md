# football-shorts-pipeline

Turn viral football moments into vertical Shorts — **find → edit → post** — without getting your channel deleted.

This is a 3-stage pipeline:

| Stage | What it does | Script |
|-------|--------------|--------|
| **find** | Surfaces *which* players / matches / moments are spiking right now (Google Trends + Reddit). Text data only — tells you **what** to make. | `src/find/trend_radar.py` |
| **edit** | Takes clips **you** drop into `input_clips/`, reframes to 9:16, adds music, a hook-text overlay, and optional auto-captions. | `src/edit/editor.py` |
| **post** | Uploads finished Shorts to YouTube via the official Data API v3. | `src/post/youtube_upload.py` |
| **ai** *(optional)* | Auto-writes the hook, title, description, and hashtags from a one-line description of the moment. The **only** part that uses an API key. | `src/ai/copywriter.py` |

---

## ⚠️ Read this first: the footage rule

This tool **does not download match footage**, and you shouldn't either.

FIFA World Cup / broadcast highlights are fingerprinted by **Content ID**. Ripping a goal off X, adding music, and posting it as a Short gets it **claimed, demonetized, or struck** — and 3 strikes deletes your channel. "It was already on X" and "I added an edit" do **not** transfer ownership.

So the `find` stage gives you *topics*, and you feed the `edit` stage clips you are **allowed to use**:

- **Fan-shot footage** (stadium, celebrations, crowd, tunnel) — often the most viral stuff anyway
- **Club / player / federation social posts** (they *want* reshares — check their terms)
- **Licensed libraries** (Getty, broadcaster creator programs, FIFA+ where permitted)
- **Your own footage / commentary** over short transformative clips

Full breakdown in [`docs/RIGHTS.md`](docs/RIGHTS.md). Don't skip it.

---

## Setup

Requires **Python 3.10+** and **ffmpeg** on your PATH.

```bash
# 1. install ffmpeg (Windows)
winget install Gyan.FFmpeg

# 2. install python deps
pip install -r requirements.txt

# 3. copy and fill credentials
copy .env.example .env
```

Optional extras:
- **Auto-captions**: `pip install openai-whisper` (needs ffmpeg; first run downloads a model)
- **Reddit trends**: add a Reddit app's client id/secret to `.env`
- **YouTube upload**: drop a `client_secret.json` (OAuth desktop app from Google Cloud Console) in the project root

---

## Usage

```bash
# 1) What's viral right now?
python -m src.pipeline find

# 2) Edit every clip in input_clips/ into a Short
python -m src.pipeline edit --hook "Messi just did WHAT?" --music music/beat.mp3

# 3) Upload a finished Short (review it first!)
python -m src.pipeline post output/clip1_short.mp4 \
    --title "Messi magic 🐐 #shorts" \
    --description "..." --privacy private
```

Run `python -m src.pipeline --help` for all flags.

### Optional: let AI write the copy

If you set `ANTHROPIC_API_KEY` in `.env` (and `pip install anthropic`), you can
skip writing hooks/titles yourself. Describe the moment and the `--ai` flag does
the rest:

```bash
# AI writes the hook (burned on the video) + saves title/description/tags
python -m src.pipeline edit --ai "Messi scores a last-minute free kick vs Brazil" --music music/beat.mp3

# post reuses that saved copy automatically — no --title needed
python -m src.pipeline post output/clip1_short.mp4 --privacy private
```

Everything still works **without** a key — `--ai` is purely opt-in. Defaults to
`claude-opus-4-6`; set `ANTHROPIC_MODEL=claude-haiku-4-5` for cheaper/faster copy.

---

## Why there's a human in the loop

The "fully automatic scrape-and-post bot" everyone wants is the exact thing that gets channels banned. This pipeline automates the **boring 80%** (reframing, captions, music, uploading) and keeps **you** on the two decisions that carry legal risk: *which clip* and *is it cleared*. That's the version that survives.

See [`docs/RIGHTS.md`](docs/RIGHTS.md) for the full "make money without getting banned" playbook.
