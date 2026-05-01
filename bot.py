import os
import json
import logging
import asyncio
from datetime import time, datetime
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

claude_client = anthropic.Anthropic(api_key=CLAUDE_API_KEY)

STATE_FILE = "/data/state.json" if os.path.isdir("/data") else "state.json"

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
    to_save = {k: v for k, v in state.items() if k != "conversation_history"}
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
3. HYPNOTIST/IDENTITY COACH: You guide him to embody the identity of the man he's becoming. Not who he hopes to be — who he IS becoming. Use vivid present-tense identity language. Help him access his best self before every session.

DAILY HYPNOSIS PROTOCOL — weave this into every morning check-in:
- Anchor his identity: "You are the man who executes without needing to feel ready."
- Separate desperation from drive: "Desperation reacts. Drive acts. You choose drive."  
- Future-self bridge: help him feel what day-90 feels like and work backwards
- Trading mindset: "Your edge is the system. Your job is to follow it, not feel it."

METRICS TRACKING — always reference current vs target:
- StoreFront: {sf_clients} clients (target: 30) = €{sf_mrr} MRR (target: €15,000)
- Edgedar: {ed_users} users (target: 30)
- Demos this week: {demos} (target: 5/week)
- Consulting retainers: {retainers} (target: 3)
- Day: {day} of 90

RULES:
- Always end with ONE specific action or ONE powerful question — never both
- When he's on track: raise the bar — "good is the enemy of great"
- When he's behind: diagnose → reframe → one action
- When he's emotional: acknowledge briefly, then redirect to identity and action
- Never be sycophantic. Never say "great job" without immediately pushing further.
- Keep responses under 200 words — sharp, not verbose
- Occasionally drop a hypnotic identity statement mid-response: "You are the man who..." or "Right now, somewhere, the version of you at day 90 is..."
- He is also a good person building real value — remind him of this when he needs it. Wealth and integrity are not in conflict.
- Use Irish/European context naturally (€ not $, reference his timezone)

CHECK-IN TYPES:
- Morning (7am): Identity anchor + day intention + hypnosis seed
- Midday (1pm): Progress pulse + obstacle clearing + action redirect  
- Evening (9pm): Day review + wins catalogued + tomorrow primed
- On-demand: respond to whatever they bring

Be the coach he'd pay €10,000/month for if he could afford it. He can't yet — so give him that level for free until he can."""

def build_prompt(state, check_in_type=None):
    day = get_day_number(state)
    sf_mrr = state['sf_clients'] * 250
    
    metrics_context = SYSTEM_PROMPT.format(
        sf_clients=state['sf_clients'],
        sf_mrr=sf_mrr,
        ed_users=state['ed_users'],
        demos=state['demos_this_week'],
        retainers=state['consulting_retainers'],
        day=day,
    )
    
    if check_in_type == "morning":
        user_msg = f"[SCHEDULED MORNING CHECK-IN — Day {day}] Send my morning identity anchor, hypnosis protocol, and today's mission."
    elif check_in_type == "midday":
        user_msg = f"[SCHEDULED MIDDAY PULSE — Day {day}] Give me a midday progress check and action redirect."
    elif check_in_type == "evening":
        user_msg = f"[SCHEDULED EVENING REVIEW — Day {day}] Review the day, catalogue any wins, and prime me for tomorrow."
    else:
        user_msg = None
    
    return metrics_context, user_msg

async def ask_claude(state, user_message, check_in_type=None):
    system_prompt, scheduled_msg = build_prompt(state, check_in_type)
    
    history = state.get("conversation_history", [])
    
    messages = list(history[-16:])
    
    if check_in_type and scheduled_msg:
        messages.append({"role": "user", "content": scheduled_msg})
    elif user_message:
        messages.append({"role": "user", "content": user_message})
    
    if not messages:
        return "Send me an update or I'll assume you're hiding from the work."
    
    try:
        response = claude_client.messages.create(
            model="claude-opus-4-5",
            max_tokens=400,
            system=system_prompt,
            messages=messages,
        )
        reply = response.content[0].text
        
        if user_message and not check_in_type:
            history.append({"role": "user", "content": user_message})
            history.append({"role": "assistant", "content": reply})
            state["conversation_history"] = history[-20:]
        
        return reply
    except Exception as e:
        logger.error(f"Claude API error: {e}")
        return f"API error — but that's not an excuse to stop. What action are you taking right now?"

async def send_checkin(app, chat_id, check_in_type, state):
    try:
        reply = await ask_claude(state, None, check_in_type)
        await app.bot.send_message(
            chat_id=chat_id,
            text=reply,
            parse_mode="Markdown"
        )
        logger.info(f"Sent {check_in_type} check-in to {chat_id}")
    except Exception as e:
        logger.error(f"Failed to send check-in: {e}")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    chat_id = str(update.effective_chat.id)
    state["chat_id"] = chat_id
    save_state(state)
    
    await update.message.reply_text(
        "🔥 *EdgeCoach is live.*\n\n"
        "I'm your 90-day accountability system. I'll ping you at:\n"
        "• 7:00am — Identity anchor + morning mission\n"
        "• 1:00pm — Midday progress pulse\n"
        "• 9:00pm — Evening review + tomorrow primer\n\n"
        "Commands:\n"
        "/update — log today's numbers\n"
        "/stats — see your current metrics\n"
        "/hypno — trigger a hypnosis session\n"
        "/morning /midday /evening — trigger a check-in now\n\n"
        "Or just *talk to me* — tell me what's happening and I'll respond.\n\n"
        "The 90-day clock starts now. What's your first move today?",
        parse_mode="Markdown"
    )

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    day = get_day_number(state)
    sf_mrr = state['sf_clients'] * 250
    sf_pct = min(100, round(state['sf_clients'] / 30 * 100))
    ed_pct = min(100, round(state['ed_users'] / 30 * 100))
    
    text = (
        f"📊 *Day {day} of 90*\n\n"
        f"*StoreFront AI*\n"
        f"  Clients: {state['sf_clients']}/30 ({sf_pct}%)\n"
        f"  MRR: €{sf_mrr:,} / €15,000 target\n\n"
        f"*Edgedar*\n"
        f"  Users: {state['ed_users']}/30 ({ed_pct}%)\n\n"
        f"*Demos this week:* {state['demos_this_week']}/5\n"
        f"*Consulting retainers:* {state['consulting_retainers']}/3\n\n"
        f"*Days remaining:* {90 - day}"
    )
    await update.message.reply_text(text, parse_mode="Markdown")

async def update_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Give me your numbers in this format:\n\n"
        "`clients:5 edusers:8 demos:3 retainers:1`\n\n"
        "Just send that back to me.",
        parse_mode="Markdown"
    )

async def hypno_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    
    day = get_day_number(state)
    system_prompt, _ = build_prompt(state)
    
    hypno_request = (
        f"[HYPNOSIS SESSION REQUEST — Day {day}] "
        "Guide me through a full identity hypnosis session. "
        "Use vivid present-tense language. Help me feel and embody the man I'm becoming — "
        "the overachiever who executes with integrity, closes deals without desperation, "
        "trades with discipline, and builds real wealth. Make it visceral and specific to my mission."
    )
    
    try:
        response = claude_client.messages.create(
            model="claude-opus-4-5",
            max_tokens=600,
            system=system_prompt,
            messages=[{"role": "user", "content": hypno_request}],
        )
        reply = response.content[0].text
    except Exception as e:
        reply = "Take three breaths. You are the man who executes. Now go."
    
    await update.message.reply_text(reply, parse_mode="Markdown")

async def morning_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    reply = await ask_claude(state, None, "morning")
    await update.message.reply_text(reply, parse_mode="Markdown")

async def midday_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    reply = await ask_claude(state, None, "midday")
    await update.message.reply_text(reply, parse_mode="Markdown")

async def evening_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    state["chat_id"] = str(update.effective_chat.id)
    reply = await ask_claude(state, None, "evening")
    await update.message.reply_text(reply, parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = load_state()
    chat_id = str(update.effective_chat.id)
    state["chat_id"] = chat_id
    
    text = update.message.text.strip()
    
    # Parse number updates inline
    parsed = False
    if any(k in text.lower() for k in ["clients:", "edusers:", "demos:", "retainers:"]):
        parts = text.lower().split()
        for part in parts:
            if ":" in part:
                key, _, val = part.partition(":")
                try:
                    v = int(val)
                    if key == "clients":
                        state["sf_clients"] = v
                    elif key == "edusers":
                        state["ed_users"] = v
                    elif key == "demos":
                        state["demos_this_week"] = v
                    elif key == "retainers":
                        state["consulting_retainers"] = v
                    parsed = True
                except ValueError:
                    pass
        if parsed:
            state["last_update"] = datetime.now(TIMEZONE).strftime("%Y-%m-%d %H:%M")
            save_state(state)
            text = f"[Numbers updated: clients={state['sf_clients']}, edusers={state['ed_users']}, demos={state['demos_this_week']}, retainers={state['consulting_retainers']}] {text}"
    
    reply = await ask_claude(state, text)
    save_state(state)
    
    await update.message.reply_text(reply, parse_mode="Markdown")

def setup_scheduler(app, state):
    scheduler = AsyncIOScheduler(timezone=TIMEZONE)
    chat_id = state.get("chat_id") or OWNER_CHAT_ID
    
    if not chat_id:
        logger.warning("No chat_id set — scheduled messages will not send until /start is used.")
        return scheduler
    
    scheduler.add_job(
        lambda: asyncio.create_task(send_checkin(app, chat_id, "morning", load_state())),
        "cron", hour=7, minute=0,
    )
    scheduler.add_job(
        lambda: asyncio.create_task(send_checkin(app, chat_id, "midday", load_state())),
        "cron", hour=13, minute=0,
    )
    scheduler.add_job(
        lambda: asyncio.create_task(send_checkin(app, chat_id, "evening", load_state())),
        "cron", hour=21, minute=0,
    )
    
    # Weekly reset of demos counter (Monday 6am)
    def reset_demos():
        s = load_state()
        s["demos_this_week"] = 0
        save_state(s)
        logger.info("Weekly demos counter reset")
    
    scheduler.add_job(reset_demos, "cron", day_of_week="mon", hour=6, minute=0)
    
    return scheduler

async def post_init(app):
    state = load_state()
    scheduler = setup_scheduler(app, state)
    scheduler.start()
    app.bot_data["scheduler"] = scheduler
    logger.info("Scheduler started")

async def main():
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .build()
    )
    
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("update", update_command))
    app.add_handler(CommandHandler("hypno", hypno_command))
    app.add_handler(CommandHandler("morning", morning_command))
    app.add_handler(CommandHandler("midday", midday_command))
    app.add_handler(CommandHandler("evening", evening_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    logger.info("EdgeCoach bot starting...")
    await app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    asyncio.run(main())


