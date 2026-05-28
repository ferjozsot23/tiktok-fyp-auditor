# TikTok FYP Auditor

Data collection pipeline for **algorithmic auditing of TikTok's For You Feed (FYF)** using sock puppet accounts. **Phase 1** of an MSc thesis on the psychological impact of TikTok's recommendation algorithm on Spanish-speaking youth.

Based on the methodology of Xue et al. (2025), adapted for TikTok's 2026 API changes (TLS fingerprinting, token rotation).

## End-to-end thesis pipeline

```
┌─────────────────────────────────────┐    ┌────────────────────────────────────┐
│  Phase 1 — THIS REPO                │    │  Phase 2 — risk classifier         │
│  tiktok-fyp-auditor                 │    │  tiktok-psych-risk-classifier      │
├─────────────────────────────────────┤    ├────────────────────────────────────┤
│  Sock puppet TikTok profile         │    │  BETO embeddings (Spanish BERT)    │
│         │                           │    │         │                          │
│         ▼                           │    │         ▼                          │
│  Playwright + cookie injection      │    │  Mean pooling → 768-dim vectors    │
│         │                           │    │         │                          │
│         ▼                           │    │         ▼                          │
│  FYP scrape (n videos / session)    │    │  RepeatedStratifiedKFold (5×5)     │
│         │                           │    │         │                          │
│         ▼                           │    │         ▼                          │
│  yt-dlp MP4 download                │    │  LR / SVM / RF + PCA               │
│         │                           │    │         │                          │
│         ▼                           │    │         ▼                          │
│  Whisper large-v3 transcription     │ ─▶ │  Wilcoxon test → best model        │
│         │                           │    │         │                          │
│         ▼                           │    │         ▼                          │
│  dataset_unified.json               │    │  risk_score per video              │
└─────────────────────────────────────┘    └────────────────────────────────────┘
```

## Dataset collected so far (April–May 2026)

| Metric | Value |
|---|---|
| Total videos collected | 470 |
| Distinct collection sessions | 11 |
| Sock puppet profile | `fitness_01` |
| Collection window | 2026-04-22 → 2026-05-18 (≈4 weeks) |
| Videos with usable Whisper transcript | 329 (70.0%) |
| Avg videos per session | ≈43 |
| Collection method | DOM scraping (Playwright) |

Additional sock puppet profiles (`control_01`, `lifestyle_01`) are scheduled for the next collection cycle to enable cross-profile comparison — the core analytical lever of the audit.

## What it does

Each run against a trained sock puppet profile:

1. Opens Chromium headless and injects the account's `sessionid` → TikTok auto-generates fresh `msToken` and `csrf_token`
2. Collects N videos from the FYF with randomized delays (5–10s) to simulate human behavior
3. Downloads MP4s with `yt-dlp` (temporary, not versioned)
4. Transcribes audio with **Whisper large-v3** (CPU, int8) in Spanish
5. Saves a session backup to `production/output/sessions/{profile}_{date}.json`
6. Appends records to the unified dataset `production/output/dataset_unified.json`

## Dataset schema

```json
{
  "session_date": "2026-04-22",
  "profile_id": "fitness_01",
  "step": 14,
  "video_id": "7627964022700117255",
  "username": "tiktok_user",
  "url": "https://www.tiktok.com/@tiktok_user/video/...",
  "description": "video description #hashtag",
  "hashtags": ["hashtag1", "hashtag2"],
  "transcript": "whisper-transcribed audio...",
  "risk_score": null
}
```

`risk_score` is populated in Phase 2 (LLM classification). The classifier for that step lives in the companion project.

## Research ethics

The raw scraped dataset retains TikTok usernames, URLs and `video_id` strings — these are required at collection time for video download and re-validation. **Anonymization is applied before any public release**: usernames are mapped to `user_NNN` aliases, the `url` field is dropped, `video_id` is hashed (SHA256 truncated), and `@mentions` inside transcripts are replaced with `@user`. The published anonymized snapshot used for the Phase 2 classifier lives at [`tiktok-psych-risk-classifier/data/tiktok.json`](../tiktok-psych-risk-classifier/data/tiktok.json). The thesis itself follows USFQ IRB / research ethics guidance separately.

## Stack

- **Python 3.13** — Poetry for dependency management
- **Playwright** — headless Chromium, cookie injection, XBogus signature
- **yt-dlp** — MP4 download
- **faster-whisper large-v3** — speech-to-text (Spanish, CPU int8)
- **Pydantic v2** — typed models for API responses and config
- **OpenAI API** — Phase 2 classification (not used in this component)

## Setup

```bash
poetry install
playwright install chromium

cp .env.example .env
# Add your SESSION_ID to .env
```

## Usage

```bash
# Collect 200 videos from a sock puppet profile
python3 -m production.collect \
  --profile control \
  --session-id <sessionid_cookie> \
  --cycles 200

# Quick test — 5 videos
python3 -m production.collect \
  --profile control \
  --session-id <sessionid_cookie> \
  --cycles 5

# PoC — full pipeline validation (22 cycles, uses SESSION_ID from .env)
python3 -m poc.pipeline
```

## Automating collection (cron)

```cron
0 9 * * * cd /path/to/tiktok-fyp-auditor && python3 -m production.collect --profile control --session-id <sid> >> production/output/logs/control.log 2>&1
```

## Project structure

```
tiktok-fyp-auditor/
├── tiktok/                   core library
│   ├── client/
│   │   ├── tiktok_client.py  Playwright client — all API calls + XBogus signing
│   │   └── urls.py           endpoint definitions
│   ├── models/               Pydantic models for API responses and params
│   ├── collectors/           feed collection logic
│   ├── bot/                  automation helpers
│   └── config.py             reads .env
├── production/
│   └── collect.py            main collection script
├── poc/                      validation and exploration scripts
├── pyproject.toml
└── .env.example
```

## Research context

- **Thesis:** *Algorithmic Auditing of TikTok's For You Feed and its Impact on the Digital Wellbeing of Spanish-Speaking Youth* — Fernando Soto, MSc AI, USFQ, 2026
- **Reference:** Xue, Y. et al. (2025). *Auditing TikTok's For You Feed.*
