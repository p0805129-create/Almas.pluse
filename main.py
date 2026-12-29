import os
import sqlite3
import asyncio

from datetime import datetime
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)

from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters
)

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tehran")

DB = "almas.db"

# ---------------- DATABASE ----------------

def connect():
    return sqlite3.connect(DB)


def setup():
    with connect() as db:

        db.execute("""
        CREATE TABLE IF NOT EXISTS accounts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            diamonds INTEGER DEFAULT 0
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS farmers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """)

        db.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            description TEXT,
            created_at TEXT
        )
        """)


def setting(key, default=""):
    with connect() as db:
        row = db.execute(
            "SELECT value FROM settings WHERE key=?",
            (key,)
        ).fetchone()

    return row[0] if row else default


def set_setting(key, value):
    with connect() as db:
        db.execute("""
        INSERT INTO settings(key,value)
        VALUES(?,?)
        ON CONFLICT(key)
        DO UPDATE SET value=excluded.value
        """, (key, value))


def log(text):
    with connect() as db:
        db.execute(
            "INSERT INTO history(description,created_at) VALUES(?,?)",
            (text, datetime.now().isoformat())
        )


# ---------------- SECURITY ----------------

def is_admin(update):
    return (
        update.effective_user
        and update.effective_user.id == ADMIN_ID
    )


# ---------------- MAIN MENU ----------------

def main_keyboard():

    return InlineKeyboardMarkup([

        [
            InlineKeyboardButton(
                "👤 مدیریت حساب‌ها",
                callback_data="accounts"
            )
        ],

        [
            InlineKeyboardButton(
                "💎 موجودی الماس",
                callback_data="balance"
            )
        ],

        [
            InlineKeyboardButton(
                "🤖 مدیریت ممبرگیرها",
                callback_data="farmers"
            )
        ],

        [
            InlineKeyboardButton(
                "📊 آمار و گزارش",
                callback_data="stats"
            )
        ],

        [
            InlineKeyboardButton(
                "⏰ زمان‌بندی",
                callback_data="schedule"
            )
        ],

        [
            InlineKeyboardButton(
                "📋 تاریخچه",
                callback_data="history"
            )
        ],

        [
            InlineKeyboardButton(
                "🟢 شروع",
                callback_data="startfarm"
            ),

            InlineKeyboardButton(
                "🔴 توقف",
                callback_data="stopfarm"
            )
        ]

    ])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):

    if not is_admin(update):
        return

    await update.message.reply_text(
        "💎 به پنل مدیریت Almas_Plus خوش آمدید!\n\n"
        "یکی از گزینه‌های زیر را انتخاب کنید:",
        reply_markup=main_keyboard()
    )


# ---------------- ACCOUNTS ----------------

async def show_accounts(query):

    with connect() as db:
        rows = db.execute(
            "SELECT id,name,diamonds FROM accounts"
        ).fetchall()

    text = "👤 حساب‌های ثبت‌شده:\n\n"

    if not rows:
        text += "هنوز حسابی ثبت نشده است."

    for row in rows:
        text += (
            f"🆔 {row[0]}\n"
            f"👤 {row[1]}\n"
            f"💎 {row[2]}\n\n"
        )

    text += "\nبرای افزودن حساب:\n/addaccount نام"

    await query.edit_message_text(text)


async def add_account(update, context):

    if not is_admin(update):
        return

    name = " ".join(context.args)

    if not name:
        await update.message.reply_text(
            "مثال:\n/addaccount Account1"
        )
        return

    with connect() as db:
        db.execute(
            "INSERT INTO accounts(name) VALUES(?)",
            (name,)
        )

    log(f"Account added: {name}")

    await update.message.reply_text(
        f"✅ حساب {name} اضافه شد."
    )


# ---------------- BALANCE ----------------

async def balance(query):

    with connect() as db:
        rows = db.execute(
            "SELECT name,diamonds FROM accounts"
        ).fetchall()

    total = sum(row[1] for row in rows)

    text = "💎 موجودی حساب‌ها\n\n"

    for name, diamonds in rows:
        text += f"👤 {name}: {diamonds} الماس\n"

    text += f"\n💎 مجموع: {total}"

    await query.edit_message_text(text)


async def change_balance(update, context):

    if not is_admin(update):
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "فرمت:\n/adddiamonds شناسه مقدار"
        )
        return

    try:
        account_id = int(context.args[0])
        amount = int(context.args[1])

        if amount <= 0:
            raise ValueError

    except ValueError:
        await update.message.reply_text(
            "شناسه و مقدار باید عدد معتبر باشند."
        )
        return

    with connect() as db:

        row = db.execute(
            "SELECT name FROM accounts WHERE id=?",
            (account_id,)
        ).fetchone()

        if not row:
            await update.message.reply_text(
                "حساب پیدا نشد."
            )
            return

        db.execute(
            "UPDATE accounts SET diamonds=diamonds+? WHERE id=?",
            (amount, account_id)
        )

    log(f"{amount} diamonds added to {row[0]}")

    await update.message.reply_text(
        "✅ الماس ثبت شد."
    )


async def remove_balance(update, context):

    if not is_admin(update):
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "فرمت:\n/removediamonds شناسه مقدار"
        )
        return

    try:
        account_id = int(context.args[0])
        amount = int(context.args[1])

        if amount <= 0:
            raise ValueError

    except ValueError:
        await update.message.reply_text(
            "مقادیر نامعتبر هستند."
        )
        return

    with connect() as db:

        row = db.execute(
            "SELECT name,diamonds FROM accounts WHERE id=?",
            (account_id,)
        ).fetchone()

        if not row or row[1] < amount:
            await update.message.reply_text(
                "حساب وجود ندارد یا موجودی کافی نیست."
            )
            return

        db.execute(
            "UPDATE accounts SET diamonds=diamonds-? WHERE id=?",
            (amount, account_id)
        )

    log(f"{amount} diamonds removed from {row[0]}")

    await update.message.reply_text(
        "✅ موجودی اصلاح شد."
    )


# ---------------- FARMERS ----------------

async def show_farmers(query):

    with connect() as db:
        rows = db.execute(
            "SELECT id,name FROM farmers"
        ).fetchall()

    text = "🤖 ممبرگیرهای ثبت‌شده:\n\n"

    if not rows:
        text += "هنوز ممبرگیری اضافه نشده است."

    for row in rows:
        text += f"🆔 {row[0]} | {row[1]}\n"

    text += "\nبرای افزودن:\n/addfarmer نام"

    await query.edit_message_text(text)


async def add_farmer(update, context):

    if not is_admin(update):
        return

    name = " ".join(context.args)

    if not name:
        await update.message.reply_text(
            "مثال:\n/addfarmer ViewPlus"
        )
        return

    with connect() as db:
        db.execute(
            "INSERT INTO farmers(name) VALUES(?)",
            (name,)
        )

    log(f"Farmer added: {name}")

    await update.message.reply_text(
        f"✅ {name} اضافه شد."
    )


async def remove_farmer(update, context):

    if not is_admin(update):
        return

    if len(context.args) != 1:
        await update.message.reply_text(
            "مثال:\n/removefarmer 1"
        )
        return

    try:
        farmer_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("شناسه نامعتبر است.")
        return

    with connect() as db:
        cursor = db.execute(
            "DELETE FROM farmers WHERE id=?",
            (farmer_id,)
        )

    if cursor.rowcount:
        log(f"Farmer removed: {farmer_id}")
        await update.message.reply_text("✅ حذف شد.")
    else:
        await update.message.reply_text("ممبرگیر پیدا نشد.")


# ---------------- SCHEDULE ----------------

async def schedule_status(query):

    start_time = setting("start_time", "08:00")
    end_time = setting("end_time", "23:00")
    active = setting("active", "0")

    await query.edit_message_text(
        "⏰ تنظیمات زمان‌بندی\n\n"
        f"شروع: {start_time}\n"
        f"پایان: {end_time}\n"
        f"وضعیت: {'🟢 فعال' if active == '1' else '🔴 غیرفعال'}\n\n"
        "تنظیم ساعت:\n"
        "/settime 08:00 23:00"
    )


async def set_time(update, context):

    if not is_admin(update):
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "مثال:\n/settime 08:00 23:00"
        )
        return

    try:
        start = datetime.strptime(
            context.args[0], "%H:%M"
        ).strftime("%H:%M")

        end = datetime.strptime(
            context.args[1], "%H:%M"
        ).strftime("%H:%M")

    except ValueError:
        await update.message.reply_text(
            "فرمت ساعت اشتباه است."
        )
        return

    set_setting("start_time", start)
    set_setting("end_time", end)

    await update.message.reply_text(
        "✅ زمان‌بندی ذخیره شد."
    )


async def scheduled_check(context):

    if setting("active", "0") != "1":
        return

    try:
        now = datetime.now(ZoneInfo(TIMEZONE))

        start = datetime.strptime(
            setting("start_time", "08:00"), "%H:%M"
        ).time()

        end = datetime.strptime(
            setting("end_time", "23:00"), "%H:%M"
        ).time()

        current = now.time()

        if start <= end:
            running = start <= current <= end
        else:
            running = current >= start or current <= end

        if running:
            await context.bot.send_message(
                chat_id=ADMIN_ID,
                text=(
                    "💎 Almas_Plus فعال است.\n"
                    "سیستم آماده بررسی تسک‌های مجاز است."
                )
            )

    except Exception as error:
        print("Scheduler error:", error)


# ---------------- CALLBACKS ----------------

async def buttons(update, context):

    query = update.callback_query

    if query.from_user.id != ADMIN_ID:
        await query.answer("دسترسی ندارید.")
        return

    await query.answer()

    action = query.data

    if action == "accounts":
        await show_accounts(query)

    elif action == "balance":
        await balance(query)

    elif action == "farmers":
        await show_farmers(query)

    elif action == "schedule":
        await schedule_status(query)

    elif action == "stats":

        with connect() as db:
            accounts = db.execute(
                "SELECT COUNT(*) FROM accounts"
            ).fetchone()[0]

            farmers = db.execute(
                "SELECT COUNT(*) FROM farmers"
            ).fetchone()[0]

            diamonds = db.execute(
                "SELECT SUM(diamonds) FROM accounts"
            ).fetchone()[0] or 0

        await query.edit_message_text(
            "📊 آمار Almas_Plus\n\n"
            f"👤 حساب‌ها: {accounts}\n"
            f"🤖 ممبرگیرها: {farmers}\n"
            f"💎 مجموع الماس: {diamonds}"
        )

    elif action == "history":

        with connect() as db:
            rows = db.execute(
                "SELECT description,created_at FROM history "
                "ORDER BY id DESC LIMIT 10"
            ).fetchall()

        text = "📋 آخرین فعالیت‌ها:\n\n"

        for description, date in rows:
            text += f"• {description}\n{date}\n\n"

        await query.edit_message_text(
            text or "تاریخچه خالی است."
        )

    elif action == "startfarm":

        set_setting("active", "1")
        log("System started")

        await query.edit_message_text(
            "🟢 سیستم فعال شد.",
            reply_markup=main_keyboard()
        )

    elif action == "stopfarm":

        set_setting("active", "0")
        log("System stopped")

        await query.edit_message_text(
            "🔴 سیستم متوقف شد.",
            reply_markup=main_keyboard()
        )


# ---------------- HELP ----------------

async def help_command(update, context):

    if not is_admin(update):
        return

    await update.message.reply_text(
        "💎 دستورات Almas_Plus\n\n"
        "/start - پنل اصلی\n"
        "/addaccount نام - افزودن حساب\n"
        "/adddiamonds ID مقدار - افزایش الماس\n"
        "/removediamonds ID مقدار - کاهش الماس\n"
        "/addfarmer نام - افزودن ممبرگیر\n"
        "/removefarmer ID - حذف ممبرگیر\n"
        "/settime 08:00 23:00 - زمان‌بندی\n"
        "/help - راهنما"
    )


# ---------------- MAIN ----------------

def main():

    if not TOKEN or not ADMIN_ID:
        raise RuntimeError(
            "BOT_TOKEN و ADMIN_ID باید تنظیم شوند."
        )

    setup()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))

    app.add_handler(CommandHandler("addaccount", add_account))
    app.add_handler(CommandHandler("adddiamonds", change_balance))
    app.add_handler(CommandHandler("removediamonds", remove_balance))

    app.add_handler(CommandHandler("addfarmer", add_farmer))
    app.add_handler(CommandHandler("removefarmer", remove_farmer))

    app.add_handler(CommandHandler("settime", set_time))

    app.add_handler(CallbackQueryHandler(buttons))

    app.job_queue.run_repeating(
        scheduled_check,
        interval=1800,
        first=10
    )

    print("Almas_Plus Started!")

    app.run_polling()


if __name__ == "__main__":
    main()
