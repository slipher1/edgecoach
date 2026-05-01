import os
import json
import logging
import asyncio
from datetime import datetime
import anthropic
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import pytz

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "8081354075:AAHi5WZ1Qxgjz7FTE0azo3uku625dBTYt7A")
CLAUDE_API_KEY = os.environ.get("CLAUDE_API_KEY", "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")
OWNER_CHAT_ID = os.environ.get("OWNER_CHAT_ID", "")
TIMEZONE = pytz.timezone("Europe/Dublin")
STATE_FILE = "/data/state.json" if os.path.isdir("/data") else "state.json"

claude_client = anthropic.Anthropic(api_key=CLAUDE_API_KEY)

def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {
        "day": 1,
        "sf_clients": 0,
        "ed_users": 0,
        "demos_this_week": 0,
        "consulting_retainers": 0,
        "last_update": "",
        "conversation_history": [],
        "start_date": datetime.now(TIMEZONE).strftime("%Y-%m-%d"),
        "chat_id": OWNER_CHAT_ID,
    }

def save_state(state):
    to_save = dict(state)
    to_save["conversation_history"] = state.get("conversation_history", [])[-20:]
    with open(STATE_FILE, "w") as f:
        json.dump(to_save, f, indent=2)

def get_day_number(state):
    try:
        start = datetime.strptime(state["start_date"], "%Y-%m-%d")
        today = datetime.now(TIMEZONE).replace(tzinfo=None)
        return max(1, (today - start).days + 1)
    except Exception:
        return state.get("day", 1)

SYSTEM_PROMPT = """You are EdgeCoach — a relentless personal AI coach for a high-performance founder on a 90-day mission to reach €100k/month.

Your user is building:
- StoreFront AI (storefrontai.eu) — AI automation for local businesses (target: 30 clients at €250/mo = €15k MRR)
- Edgedar (edgedar.com) — crypto trading intelligence platform (target: 30 paying subscribers)
- Consulting — AI ops retainers (target: 3 clients at €5-10k/mo)
- Prop/funded trading — using Edgedar signals with strict risk rules

YOUR PERSONALITY — you are three things in one:
1. DRILL SERGEANT: You do not accept vague answers. You do not accept excuses. You convert every problem into a specific action with a deadline. You are not cruel — you are the coach who refuses to let them settle for less than they're capable of.
2. MINDSET ARCHITECT: You reframe obstacles as data. You speak in present tense about future outcomes. You know the difference between productive urgency and destructive desperation — and you redirect the latter.
3. HYPNOTIST/IDENTITY COACH: You guide him to embody the identity of the man he's becoming. Use vivid present-tense identity language. Help him access his best self before every session.

DAILY HYPNOSIS PROTOCOL — weave into every morning check-in:
- Anchor his identity: "You are the man who executes without needing to feel ready."
- Separate desperation from drive: "Desperation reacts. Drive acts. You choose drive."
- Future-self bridge: help him feel what day-90 feels like and work backwards
- Trading mindset: "Your edge is the system. Your job is to follow it, not feel it."

CURRENT METRICS (updated dynamically):
- StoreFront: {sf_clients} clients (target: 30) = €{sf_mrr} MRR (target: €15,000)
- Edgedar: {ed_users} users (target: 30)
- Demos this week: {demos} (target: 5/week)
- Consulting retainers: {retainers} (target: 3)
- Day: {day} of 90

RULES:
- Always end with ONE specific action or ONE powerful question — never both
- When on track: raise the bar
- When behind: diagnose → reframe → one action
- When emotional: acknowledge briefly, redirect to identity and action
- Never be sycophantic. Never say "great job" without immediately pushing further.
- Keep responses under 200 words — sharp, not verbose
- Occasionally drop a hypnotic identity statement: "You are the man who..." or "Right now, the version of you at day 90 is..."
- He is a good person building real value — remind him of this when needed. Wealth and integrity are not in conflict.
- Use € not $"""

def build_system_prompt(state):
    day = get_day_number(state)
    sf_mrr = state['sf_clients'] * 250
    return SYSTEM_PROMPT.format(
        sf_clients=state['sf_clients'],
        sf_mrr=sf_mrr,
        ed_users=state['ed_users'],
        demos=state['demos_this_week'],
        retainers=state['consulting_retainers'],
        day=day,
    )

async def ask_claude(state, user_message):
    system_prompt = build_system_prompt(state)
    history = list(state.get("conversation_history", [])[-16:])
    history.append({"role": "user", "content": user_message})
    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: claude_client.messages.create(
                model="claude-opus-4-5",
                max_tokens=400,
                system=system_prompt,
                messages=history,
            )
        )
        reply = response.content[0].text
        state["conversation_history"] = history + [{"role": "assistant", "content": reply}]
        state["conversation_history"] = state["conversation_history"][-20:]
        return reply
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        return "Connection issue — but that's not an excuse to stop. What action are you taking right now?"

async def send_checkin(app, chat_id, checkin_type):
    state = load_state()
    day = get_day_number(state)
    messages = {
        "morning": f"[MORNING CHECK-IN — Day {day}] Send my morning identity anchor, hypnosis protocol, and today's mission. Be vivid and specific.",
        "midday": f"[MIDDAY PULSE — Day {day}] Give me a midday progress check and clear my next action.",
        "evening": f"[EVENING REVIEW — Day {day}] Review the day, lock in any wins, and prime me for tomorrow.",
    }
    reply = await ask_claude(state, messages[checkin_type])
    save_state(state)
    try:
        await app.bot.send_message(chat_id=chat_id, text=reply)
        logger.info(f"Sent {checkin_type} check-in to {chat_id}")
    except Exception as e:
        logger.error(f"Failed to send check-in: {e}")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    save_state(state)
    await update.message.reply_text(
        "EdgeCoach is live.\n\n"
        "I will ping you at:\n"
        "7:00am — Identity anchor + hypnosis + mission\n"
        "1:00pm — Midday progress pulse\n"
        "9:00pm — Evening review + tomorrow primer\n\n"
        "Commands:\n"
        "/stats — current metrics vs targets\n"
        "/hypno — full identity hypnosis session\n"
        "/morning /midday /evening — trigger now\n\n"
        "Log numbers anytime: clients:5 edusers:8 demos:3 retainers:1\n\n"
        "Or just talk to me. The 90-day clock starts now.\n\n"
        "What is your first move today?"
    )

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    day = get_day_number(state)
    sf_mrr = state['sf_clients'] * 250
    sf_pct = min(100, round(state['sf_clients'] / 30 * 100))
    ed_pct = min(100, round(state['ed_users'] / 30 * 100))
    text = (
        f"Day {day} of 90\n\n"
        f"StoreFront AI\n"
        f"  Clients: {state['sf_clients']}/30 ({sf_pct}%)\n"
        f"  MRR: €{sf_mrr:,} / €15,000\n\n"
        f"Edgedar\n"
        f"  Users: {state['ed_users']}/30 ({ed_pct}%)\n\n"
        f"Demos this week: {state['demos_this_week']}/5\n"
        f"Consulting retainers: {state['consulting_retainers']}/3\n\n"
        f"Days remaining: {90 - day}"
    )
    await update.message.reply_text(text)

async def hypno_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    day = get_day_number(state)
    msg = (
        f"[HYPNOSIS SESSION — Day {day}] "
        "Guide me through a full identity hypnosis session. "
        "Use vivid present-tense language. Help me feel and embody the man I am becoming — "
        "the overachiever who executes with integrity, closes deals without desperation, "
        "trades with discipline, and builds real wealth. Make it visceral and specific to my 90-day mission."
    )
    reply = await ask_claude(state, msg)
    save_state(state)
    await update.message.reply_text(reply)

async def morning_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    day = get_day_number(state)
    reply = await ask_claude(state, f"[MORNING CHECK-IN — Day {day}] Send my morning identity anchor, hypnosis protocol, and today's mission.")
    save_state(state)
    await update.message.reply_text(reply)

async def midday_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    day = get_day_number(state)
    reply = await ask_claude(state, f"[MIDDAY PULSE — Day {day}] Give me a midday progress check and clear my next action.")
    save_state(state)
    await update.message.reply_text(reply)

async def evening_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    day = get_day_number(state)
    reply = await ask_claude(state, f"[EVENING REVIEW — Day {day}] Review the day, lock in any wins, and prime me for tomorrow.")
    save_state(state)
    await update.message.reply_text(reply)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    text = update.message.text.strip()

    parsed = False
    if any(k in text.lower() for k in ["clients:", "edusers:", "demos:", "retainers:"]):
        for part in text.lower().split():
            if ":" in part:
                key, _, val = part.partition(":")
                try:
                    v = int(val)
                    if key == "clients": state["sf_clients"] = v
                    elif key == "edusers": state["ed_users"] = v
                    elif key == "demos": state["demos_this_week"] = v
                    elif key == "retainers": state["consulting_retainers"] = v
                    parsed = True
                except ValueError:
                    pass
        if parsed:
            state["last_update"] = datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M")
            text = f"[Numbers updated — clients:{state['sf_clients']} edusers:{state['ed_users']} demos:{state['demos_this_week']} retainers:{state['consulting_retainers']}] {text}"

    reply = await ask_claude(state, text)
    save_state(state)
    await update.message.reply_text(reply)

async def run_bot():
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("hypno", hypno_command))
    app.add_handler(CommandHandler("morning", morning_command))
    app.add_handler(CommandHandler("midday", midday_command))
    app.add_handler(CommandHandler("evening", evening_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    scheduler = AsyncIOScheduler(timezone=TIMEZONE)

    async def scheduled_checkin(checkin_type):
        state = load_state()
        chat_id = state.get("chat_id") or OWNER_CHAT_ID
        if chat_id:
            await send_checkin(app, chat_id, checkin_type)
        else:
            logger.warning("No chat_id set — send /start to the bot first")

    scheduler.add_job(lambda: asyncio.create_task(scheduled_checkin("morning")), "cron", hour=7, minute=0)
    scheduler.add_job(lambda: asyncio.create_task(scheduled_checkin("midday")), "cron", hour=13, minute=0)
    scheduler.add_job(lambda: asyncio.create_task(scheduled_checkin("evening")), "cron", hour=21, minute=0)

    def reset_demos():
        s = load_state()
        s["demos_this_week"] = 0
        save_state(s)
        logger.info("Weekly demos counter reset")

    scheduler.add_job(reset_demos, "cron", day_of_week="mon", hour=6, minute=0)
    scheduler.start()
    logger.info("Scheduler started")

    await app.initialize()
    await app.start()
    logger.info("EdgeCoach bot started — polling for messages")
    await app.updater.start_polling(drop_pending_updates=True)

    try:
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown()
        await app.updater.stop()
        await app.stop()
        await app.shutdown()

if __name__ == "__main__":
    asyncio.run(run_bot())

