---
name: claude-video
description: >-
  Self-improving video watching & viral production skill built on bradautomates/claude-video.
  Watches uploaded local videos or URLs using scene-aware deduplicated frame extraction and
  transcripts, analyzes viral hooks/pacing/mechanics, applies accumulated lessons from PLAYBOOK.md,
  and automatically learns new reusable viral rules and user preferences after every watched video.
license: MIT
metadata:
  source: "https://github.com/bradautomates/claude-video"
  version: "1.0.0-evolving"
---

# claude-video (Self-Improving Video Intelligence Skill)

This skill combines `bradautomates/claude-video`'s scene-aware video watching engine (`scripts/watch.py`) with a **persistent self-improvement loop** (`PLAYBOOK.md` + SQLite `skill_lessons`) so every watched video and every user feedback note permanently upgrades future video analysis and viral video production.

## Step 1 — Load Accumulated Skill Memory (Always First!)
Before watching or producing a video, read the living playbook beside this file:
- `PLAYBOOK.md` (auto-updated after every video watched and every user preference learned).
Apply all active rules (`user_preference`, `hook`, `pacing`, `visual`, `audio`, `retention`) with highest priority given to `user_preference`.

## Step 2 — Watch the Video with `claude-video`
Run the bundled `scripts/watch.py` script (Windows-optimized `ffmpeg` metadata + scene-change detection + 16×16 RGB deduplication):

```powershell
python ".agents/skills/claude-video/scripts/watch.py" "<video-path-or-url>" --engine local --detail balanced --max-frames 10 --resolution 512 --no-whisper --out-dir "<work-dir>"
```

Inspect every chronological frame (`t=MM:SS`) listed in the report using the image viewer / Vision model. Combine visual evidence (hooks, cuts, colors, typography, flags/crests, physics/mechanics, payoff climax) with any transcript.

## Step 3 — Diagnose & Produce Original Viral Video
- Never copy the reference 1-to-1; preserve the underlying retention psychology, pacing rhythm, and climax payoff while creating an original concept/design.
- If country flags or sports team crests appear, recognize them and use `lib/emblem-research.mjs` to research unknown flags/crests on the web (writing only clean country/team names without `Flag` prefixes).
- Use `sfxwright` + Openverse (`Freesound • CC0`) for clean, mastered (`-14 LUFS`) synced audio.

## Step 4 — Self-Improve (Distill & Persist New Lessons)
After watching a reference video, finishing a production, or receiving a user correction/note:
1. Extract 1–3 concrete, non-duplicate, reusable lessons (categorized as `hook`, `pacing`, `visual`, `audio`, `retention`, or `user_preference`).
2. Save them to SQLite `skill_lessons` (via `lib/claude-video.mjs` or `/api/skill/learn`) and regenerate `PLAYBOOK.md`.
3. Never repeat a mistake already logged in `PLAYBOOK.md`.
