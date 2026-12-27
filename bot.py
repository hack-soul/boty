
import os
import io
import sqlite3
import logging
import secrets
from datetime import datetime, timezone

from PIL import Image, ImageDraw, ImageFont
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes
)

# CONFIGURATION
TOKEN = os.environ["BOT_TOKEN"]
ADMIN_IDS = {
    int(x.strip())
    for x in os.getenv("ADMIN_IDS", "").split(",")
    if x.strip()
}
DB = os.getenv("DB_PATH", "aviator.db")

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)
rng = secrets.SystemRandom()


# DATABASE
def db():
    con = sqlite3.connect(DB, timeout=30)
    con.execute("PRAGMA busy_timeout=30000")

    con.execute("""
        CREATE TABLE IF NOT EXISTS users (
            uid INTEGER PRIMARY KEY,
            username TEXT,
            premium_until TEXT,
            joined TEXT
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS signals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            multiplier TEXT,
            note TEXT,
            created TEXT
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid INTEGER,
            amount TEXT,
            reference TEXT,
            created TEXT
        )
    """)

    # Add user-specific signal ownership to existing databases.
    columns = {
        row[1] for row in
        con.execute("PRAGMA table_info(signals)").fetchall()
    }

    if "user_id" not in columns:
        con.execute("ALTER TABLE signals ADD COLUMN user_id INTEGER")

    con.commit()
    return con


def is_admin(uid):
    return uid in ADMIN_IDS


def premium(uid):
    with db() as con:
        row = con.execute(
            "SELECT premium_until FROM users WHERE uid=?",
            (uid,)
        ).fetchone()

    return bool(row and row[0] == "LIFETIME")


def register_user(user):
    with db() as con:
        now = datetime.now(timezone.utc).isoformat()

        con.execute("""
            INSERT OR IGNORE INTO users(uid, username, joined)
            VALUES(?,?,?)
        """, (user.id, user.username or "", now))

        con.execute(
            "UPDATE users SET username=? WHERE uid=?",
            (user.username or "", user.id)
        )


# MAIN MENU
def main_menu():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🎯 GET SIGNAL", callback_data="signal"
            ),
            InlineKeyboardButton(
                "💎 PREMIUM", callback_data="premium"
            )
        ],
        [
            InlineKeyboardButton(
                "👤 MY ACCOUNT", callback_data="account"
            ),
            InlineKeyboardButton(
                "📜 HISTORY", callback_data="history"
            )
        ],
        [
            InlineKeyboardButton(
                "📩 CONTACT ADMIN", callback_data="contact"
            )
        ]
    ])


# RANDOM SIGNAL GENERATOR
def generate_multiplier():
    return f"{rng.uniform(1.20, 10.00):.2f}"


def create_signal(uid):
    multiplier = generate_multiplier()
    created = datetime.now(timezone.utc).isoformat()
    note = "Randomly generated illustrative signal"

    with db() as con:
        cur = con.execute("""
            INSERT INTO signals(user_id, multiplier, note, created)
            VALUES(?,?,?,?)
        """, (uid, multiplier, note, created))

        sid = cur.lastrowid

    return sid, multiplier, note


# SIGNAL IMAGE
def signal_png(multiplier, sid, note):
    w, h = 1000, 620

    im = Image.new("RGB", (w, h), "#101018")
    d = ImageDraw.Draw(im)

    def font(size, bold=False):
        paths = [
            "/usr/share/fonts/truetype/dejavu/" +
            ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
            "C:/Windows/Fonts/arial.ttf"
        ]

        for path in paths:
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass

        return ImageFont.load_default()

    d.rounded_rectangle(
        (24, 24, w-24, h-24),
        radius=28,
        outline="#e83e55",
        width=4
    )

    d.text(
        (65, 55), "AVIATOR GLITCH",
        font=font(48, True), fill="white"
    )

    d.text(
        (68, 116), "BEYOND THE ORDINARY",
        font=font(22, True), fill="#e83e55"
    )

    d.line((65, 165, 935, 165), fill="#393945", width=3)

    d.text(
        (70, 215), "RANDOM SIGNAL",
        font=font(25, True), fill="#a9a9b8"
    )

    value = f"{multiplier}x"
    f = font(120, True)
    bounds = d.textbbox((0, 0), value, font=f)

    d.text(
        ((w-(bounds[2]-bounds[0]))/2, 270),
        value, font=f, fill="#ff526a"
    )

    timestamp = datetime.now(timezone.utc).strftime(
        "%d %b %Y, %H:%M UTC"
    )

    d.text(
        (70, 475),
        f"SIGNAL #{sid}  •  {timestamp}",
        font=font(20), fill="#ddddE8"
    )

    d.text(
        (70, 520), note[:90],
        font=font(18), fill="#9d9dab"
    )

    d.text(
        (70, 565),
        "Random illustration only • No outcome guaranteed",
        font=font(15), fill="#777786"
    )

    out = io.BytesIO()
    out.name = f"signal_{sid}.png"
    im.save(out, format="PNG")
    out.seek(0)

    return out


# GENERATE AND SEND A NEW SIGNAL
async def send_signal(chat_id, uid, context):
    sid, multiplier, note = create_signal(uid)

    photo = signal_png(multiplier, sid, note)

    await context.bot.send_photo(
        chat_id=chat_id,
        photo=photo,
        caption=(
            f"✦ AVIATOR GLITCH ✦\n\n"
            f"Signal ID: #{sid}\n"
            f"Multiplier: {multiplier}x\n\n"
            "Random illustrative value only. "
            "Not an actual game prediction."
        )
    )


# START
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    register_user(user)

    await update.message.reply_text(
        "✦ AVIATOR GLITCH ✦\n"
        "BEYOND THE ORDINARY\n\n"
        "Welcome. Choose an option below.",
        reply_markup=main_menu()
    )


# BUTTONS
async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    uid = q.from_user.id

    if q.data == "signal":

        if not premium(uid):
            await q.message.reply_text(
                "🔒 Premium membership required."
            )
            return

        try:
            # FRESH RANDOM SIGNAL ON EVERY CLICK
            await send_signal(q.message.chat_id, uid, context)

        except TelegramError:
            log.exception("Signal delivery failed")
            await q.message.reply_text(
                "Signal delivery failed. Please try again."
            )

    elif q.data == "premium":
        await q.message.reply_text(
            "💎 PREMIUM ACCESS\n\n"
            "Contact admin for activation.\n\n"
            "Your Telegram ID: " + str(uid) + "\n"
            "Admin: " + os.getenv(
                "ADMIN_CONTACT", "@your_admin_username"
            )
        )

    elif q.data == "account":
        status = "PREMIUM ✓" if premium(uid) else "FREE"

        await q.message.reply_text(
            f"👤 ACCOUNT\n"
            f"Telegram ID: {uid}\n"
            f"Membership: {status}"
        )

    elif q.data == "history":

        if not premium(uid):
            await q.message.reply_text(
                "🔒 Premium membership required."
            )
            return

        with db() as con:
            rows = con.execute("""
                SELECT id, multiplier, created
                FROM signals
                WHERE user_id=?
                ORDER BY id DESC LIMIT 10
            """, (uid,)).fetchall()

        history = "\n".join(
            f"#{r[0]} — {r[1]}x — {r[2][:16]}"
            for r in rows
        )

        await q.message.reply_text(
            "📜 YOUR SIGNAL HISTORY\n\n" +
            (history or "No signals generated yet.")
        )

    elif q.data == "contact":
        await q.message.reply_text(
            "Contact admin: " +
            os.getenv("ADMIN_CONTACT", "@your_admin_username")
        )


# ADMIN PANEL
async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("Not authorised.")
        return

    await update.message.reply_text(
        "ADMIN COMMANDS\n\n"
        "/activate USER_ID\n"
        "/sendfirst USER_ID\n"
        "/revoke USER_ID\n"
        "/users\n"
        "/stats\n"
        "/setsignal 2.45 optional note\n"
        "/payment USER_ID AMOUNT REFERENCE\n"
        "/broadcast message"
    )


# APPROVE USER + AUTOMATIC FIRST SIGNAL
async def activate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: /activate USER_ID"
        )
        return

    uid = int(context.args[0])

    with db() as con:
        con.execute("""
            INSERT OR IGNORE INTO users(uid, username, joined)
            VALUES(?,?,?)
        """, (
            uid, "",
            datetime.now(timezone.utc).isoformat()
        ))

        con.execute("""
            UPDATE users
            SET premium_until='LIFETIME'
            WHERE uid=?
        """, (uid,))

    await update.message.reply_text(
        f"Premium activated for {uid}."
    )

    try:
        await context.bot.send_message(
            uid,
            "💎 Your premium access has been activated!"
        )

        # AUTOMATIC FIRST SIGNAL
        await send_signal(uid, uid, context)

        await update.message.reply_text(
            "✅ First random signal sent successfully."
        )

    except TelegramError as error:
        log.warning("Activation delivery error: %s", error)

        await update.message.reply_text(
            "Premium activated, but Telegram could not deliver "
            "the first signal. Ask the user to open the bot "
            "and press /start, then use /sendfirst USER_ID."
        )


# RETRY FIRST SIGNAL
async def sendfirst(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: /sendfirst USER_ID"
        )
        return

    uid = int(context.args[0])

    if not premium(uid):
        await update.message.reply_text("User is not premium.")
        return

    try:
        await send_signal(uid, uid, context)
        await update.message.reply_text("First signal sent.")

    except TelegramError:
        await update.message.reply_text(
            "Could not send. User must open the bot and press /start."
        )


# REVOKE
async def revoke(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if len(context.args) != 1 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: /revoke USER_ID"
        )
        return

    uid = int(context.args[0])

    with db() as con:
        con.execute(
            "UPDATE users SET premium_until=NULL WHERE uid=?",
            (uid,)
        )

    await update.message.reply_text(
        f"Premium revoked for {uid}."
    )


# USERS / STATS
async def users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    with db() as con:
        total = con.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        paid = con.execute("""
            SELECT COUNT(*) FROM users
            WHERE premium_until='LIFETIME'
        """).fetchone()[0]

        total_signals = con.execute(
            "SELECT COUNT(*) FROM signals WHERE user_id IS NOT NULL"
        ).fetchone()[0]

    await update.message.reply_text(
        f"Total users: {total}\n"
        f"Premium users: {paid}\n"
        f"Generated signals: {total_signals}"
    )


# MANUAL SIGNAL RECORD
async def set_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: /setsignal 2.45 optional note"
        )
        return

    try:
        multiplier = float(context.args[0])
        if multiplier <= 0:
            raise ValueError
    except ValueError:
        await update.message.reply_text("Invalid multiplier.")
        return

    note = " ".join(context.args[1:]) or "Admin record"

    with db() as con:
        cur = con.execute("""
            INSERT INTO signals(multiplier, note, created)
            VALUES(?,?,?)
        """, (
            f"{multiplier:.2f}",
            note,
            datetime.now(timezone.utc).isoformat()
        ))

        sid = cur.lastrowid

    await update.message.reply_text(
        f"Manual record saved: #{sid}"
    )


# PAYMENT RECORD
async def payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    if len(context.args) < 3 or not context.args[0].isdigit():
        await update.message.reply_text(
            "Usage: /payment USER_ID AMOUNT REFERENCE"
        )
        return

    uid = int(context.args[0])
    amount = context.args[1]
    reference = " ".join(context.args[2:])

    with db() as con:
        con.execute("""
            INSERT INTO payments(uid, amount, reference, created)
            VALUES(?,?,?,?)
        """, (
            uid, amount, reference,
            datetime.now(timezone.utc).isoformat()
        ))

    await update.message.reply_text("Payment saved.")


# BROADCAST
async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id):
        return

    message = " ".join(context.args)

    if not message:
        await update.message.reply_text(
            "Usage: /broadcast your message"
        )
        return

    with db() as con:
        ids = [
            row[0] for row in
            con.execute("SELECT uid FROM users").fetchall()
        ]

    sent = 0

    for uid in ids:
        try:
            await context.bot.send_message(uid, message)
            sent += 1
        except TelegramError:
            log.warning("Broadcast failed for %s", uid)

    await update.message.reply_text(
        f"Broadcast sent: {sent}/{len(ids)}"
    )


# RUN BOT
def main():
    if not ADMIN_IDS:
        raise RuntimeError("Set ADMIN_IDS environment variable.")

    with db():
        pass

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin))

    app.add_handler(CommandHandler("activate", activate))
    app.add_handler(CommandHandler("sendfirst", sendfirst))
    app.add_handler(CommandHandler("revoke", revoke))

    app.add_handler(CommandHandler("users", users))
    app.add_handler(CommandHandler("stats", users))
    app.add_handler(CommandHandler("setsignal", set_signal))
    app.add_handler(CommandHandler("payment", payment))
    app.add_handler(CommandHandler("broadcast", broadcast))

    app.add_handler(CallbackQueryHandler(buttons))

    log.info("AVIATOR GLITCH BOT STARTING...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
