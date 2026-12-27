import os, sqlite3, logging, io
from datetime import datetime, timezone
from PIL import Image, ImageDraw, ImageFont
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

TOKEN = os.environ['BOT_TOKEN']
ADMIN_IDS = {int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip()}
DB = os.getenv('DB_PATH', 'aviator.db')
logging.basicConfig(level=logging.INFO)


def db():
    con = sqlite3.connect(DB)
    con.execute('CREATE TABLE IF NOT EXISTS users (uid INTEGER PRIMARY KEY, username TEXT, premium_until TEXT, joined TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS signals (id INTEGER PRIMARY KEY AUTOINCREMENT, multiplier TEXT, note TEXT, created TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS payments (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, amount TEXT, reference TEXT, created TEXT)')
    return con


def is_admin(uid): return uid in ADMIN_IDS

def premium(uid):
    with db() as c:
        row = c.execute('SELECT premium_until FROM users WHERE uid=?', (uid,)).fetchone()
    return bool(row and row[0] and row[0] == 'LIFETIME')


def main_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton('🎯 GET SIGNAL', callback_data='signal'), InlineKeyboardButton('💎 PREMIUM', callback_data='premium')],
        [InlineKeyboardButton('👤 MY ACCOUNT', callback_data='account'), InlineKeyboardButton('📜 HISTORY', callback_data='history')],
        [InlineKeyboardButton('📩 CONTACT ADMIN', callback_data='contact')]
    ])


def signal_png(multiplier, sid, note):
    w, h = 1000, 620
    im = Image.new('RGB', (w, h), '#101018')
    d = ImageDraw.Draw(im)
    def font(size, bold=False):
        paths = ['/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf' if bold else '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'C:/Windows/Fonts/arial.ttf']
        for p in paths:
            try: return ImageFont.truetype(p, size)
            except: pass
        return ImageFont.load_default()
    d.rounded_rectangle((24,24,w-24,h-24), radius=28, outline='#e83e55', width=4)
    d.text((65,55), 'AVIATOR GLITCH', font=font(48, True), fill='#ffffff')
    d.text((68,116), 'BEYOND THE ORDINARY', font=font(22, True), fill='#e83e55')
    d.line((65,165,935,165), fill='#393945', width=3)
    d.text((70,215), 'PUBLISHED SIGNAL', font=font(25, True), fill='#a9a9b8')
    box = d.textbbox((0,0), f'{multiplier}x', font=font(120, True))
    d.text(((w-(box[2]-box[0]))/2, 270), f'{multiplier}x', font=font(120, True), fill='#ff526a')
    d.text((70,475), f'SIGNAL #{sid}   •   {datetime.now().strftime("%d %b %Y, %H:%M UTC")}', font=font(20), fill='#ddddE8')
    d.text((70,520), (note or 'Admin-published signal')[:90], font=font(18), fill='#9d9dab')
    d.text((70,565), 'Informational only • No outcome is guaranteed', font=font(15), fill='#777786')
    out = io.BytesIO(); im.save(out, format='PNG'); out.seek(0); return out


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    with db() as c:
        c.execute('INSERT OR IGNORE INTO users(uid, username, joined) VALUES(?,?,?)', (u.id, u.username or '', datetime.now(timezone.utc).isoformat()))
        c.execute('UPDATE users SET username=? WHERE uid=?', (u.username or '', u.id))
    await update.message.reply_text('✦ AVIATOR GLITCH ✦\nBEYOND THE ORDINARY\n\nWelcome. Choose an option below.', reply_markup=main_menu())


async def show_signal(chat_id, context):
    with db() as c: row = c.execute('SELECT id,multiplier,note FROM signals ORDER BY id DESC LIMIT 1').fetchone()
    if not row:
        await context.bot.send_message(chat_id, 'No signal has been published yet. Please check back later.')
        return
    await context.bot.send_photo(chat_id, signal_png(row[1], row[0], row[2]), caption=f'AVIATOR GLITCH • Signal #{row[0]}\nAdmin-published information only; no guaranteed result.')


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; await q.answer(); uid = q.from_user.id
    if q.data == 'signal':
        if not premium(uid): await q.message.reply_text('🔒 Signals are for premium members. Tap PREMIUM for access details.')
        else: await show_signal(q.message.chat_id, context)
    elif q.data == 'premium':
        await q.message.reply_text('💎 PREMIUM ACCESS\n\nOne-time manual activation. Contact the admin with your Telegram username and payment reference. Access is activated after manual verification.\n\nAdmin: ' + os.getenv('ADMIN_CONTACT', '@your_admin_username'))
    elif q.data == 'account':
        await q.message.reply_text(f'👤 Account\nTelegram ID: {uid}\nMembership: {"PREMIUM ✓" if premium(uid) else "FREE"}')
    elif q.data == 'history':
        if not premium(uid): await q.message.reply_text('🔒 Signal history is for premium members.')
        else:
            with db() as c: rows = c.execute('SELECT id,multiplier,created FROM signals ORDER BY id DESC LIMIT 10').fetchall()
            await q.message.reply_text('📜 RECENT SIGNALS\n' + ('\n'.join(f'#{r[0]} — {r[1]}x — {r[2][:16]}' for r in rows) if rows else 'No signals yet.'))
    elif q.data == 'contact':
        await q.message.reply_text('Contact admin: ' + os.getenv('ADMIN_CONTACT', '@your_admin_username'))


async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return await update.message.reply_text('Not authorised.')
    await update.message.reply_text('ADMIN COMMANDS\n/setsignal 2.45 optional note\n/activate USER_ID\n/revoke USER_ID\n/users\n/stats\n/payment USER_ID AMOUNT REFERENCE\n/broadcast message')


async def set_signal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if not context.args: return await update.message.reply_text('Usage: /setsignal 2.45 optional note')
    mult = context.args[0]
    try:
        if float(mult) <= 0: raise ValueError()
    except ValueError: return await update.message.reply_text('Enter a valid positive multiplier, e.g. /setsignal 2.45')
    note = ' '.join(context.args[1:])
    with db() as c:
        cur = c.execute('INSERT INTO signals(multiplier,note,created) VALUES(?,?,?)', (mult, note, datetime.now(timezone.utc).isoformat()))
        sid = cur.lastrowid
    await update.message.reply_text(f'Published signal #{sid}: {mult}x')


async def activate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if len(context.args) != 1 or not context.args[0].isdigit(): return await update.message.reply_text('Usage: /activate USER_ID')
    uid = int(context.args[0])
    with db() as c:
        c.execute('INSERT OR IGNORE INTO users(uid,username,joined) VALUES(?,?,?)', (uid,'',datetime.now(timezone.utc).isoformat()))
        c.execute("UPDATE users SET premium_until='LIFETIME' WHERE uid=?", (uid,))
    await update.message.reply_text(f'Premium activated for {uid}.')
    try: await context.bot.send_message(uid, '💎 Your premium access has been activated!')
    except Exception: pass


async def revoke(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if len(context.args) != 1 or not context.args[0].isdigit(): return await update.message.reply_text('Usage: /revoke USER_ID')
    with db() as c: c.execute('UPDATE users SET premium_until=NULL WHERE uid=?', (int(context.args[0]),))
    await update.message.reply_text('Premium access revoked.')


async def users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    with db() as c:
        total = c.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        paid = c.execute("SELECT COUNT(*) FROM users WHERE premium_until='LIFETIME'").fetchone()[0]
    await update.message.reply_text(f'Total users: {total}\nPremium users: {paid}')


async def payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    if len(context.args) < 3: return await update.message.reply_text('Usage: /payment USER_ID AMOUNT REFERENCE')
    uid, amount = int(context.args[0]), context.args[1]; ref = ' '.join(context.args[2:])
    with db() as c: c.execute('INSERT INTO payments(uid,amount,reference,created) VALUES(?,?,?,?)', (uid,amount,ref,datetime.now(timezone.utc).isoformat()))
    await update.message.reply_text('Payment record saved. Activate separately with /activate USER_ID.')


async def broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_admin(update.effective_user.id): return
    msg = ' '.join(context.args)
    if not msg: return await update.message.reply_text('Usage: /broadcast your message')
    with db() as c: ids = [r[0] for r in c.execute('SELECT uid FROM users').fetchall()]
    ok = 0
    for uid in ids:
        try: await context.bot.send_message(uid, msg); ok += 1
        except Exception: pass
    await update.message.reply_text(f'Broadcast sent to {ok}/{len(ids)} users.')


def main():
    db().close()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler('start', start)); app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(CommandHandler('admin', admin)); app.add_handler(CommandHandler('setsignal', set_signal))
    app.add_handler(CommandHandler('activate', activate)); app.add_handler(CommandHandler('revoke', revoke))
    app.add_handler(CommandHandler('users', users)); app.add_handler(CommandHandler('stats', users))
    app.add_handler(CommandHandler('payment', payment)); app.add_handler(CommandHandler('broadcast', broadcast))
    app.run_polling(drop_pending_updates=True)

if __name__ == '__main__': main()
