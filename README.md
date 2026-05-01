# EdgeCoach — Telegram Accountability Bot

Your 90-day AI accountability coach. Pings you 3x daily, tracks your metrics, and runs identity hypnosis sessions.

## Deployment on Render (Step by Step)

### Step 1 — Push to GitHub
1. Create a free GitHub account at github.com if you don't have one
2. Create a new repository called `edgecoach`
3. Upload these 4 files: `bot.py`, `requirements.txt`, `render.yaml`, `README.md`

### Step 2 — Deploy on Render
1. Go to render.com and sign up (free)
2. Click **New** → **Blueprint**
3. Connect your GitHub account
4. Select your `edgecoach` repository
5. Render will auto-detect `render.yaml` and configure everything
6. Click **Apply** — deployment starts automatically

### Step 3 — Set your Chat ID
1. Once deployed, open Telegram and message your bot
2. Type `/start`
3. The bot will save your chat ID automatically
4. Scheduled messages (7am, 1pm, 9pm Dublin time) will now work

---

## Commands

| Command | What it does |
|---|---|
| `/start` | Registers you + introduces the bot |
| `/stats` | Shows your current metrics vs targets |
| `/update` | Prompts you to log numbers |
| `/hypno` | Triggers a full identity hypnosis session |
| `/morning` | Triggers morning check-in now |
| `/midday` | Triggers midday pulse now |
| `/evening` | Triggers evening review now |

## Logging Your Numbers

Just send a message like:
```
clients:5 edusers:8 demos:3 retainers:1
```

The bot parses it, updates your dashboard, and responds with a coach message.

## Scheduled Check-ins (Dublin time)
- **7:00am** — Identity anchor + hypnosis + today's mission
- **1:00pm** — Midday progress pulse + obstacle clearing
- **9:00pm** — Day review + wins + tomorrow primed

## 90-Day Targets
- StoreFront AI: 30 clients @ €250/mo = €15,000 MRR
- Edgedar: 30 paying subscribers
- Consulting: 3 retainers @ €5-10k/mo
- Weekly demos: 5 per week minimum
