#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
QOVOQ BOT - Telegram bot with admin panel, registration (phone), daily/monthly stats,
admin <-> user messaging, user deletion and persistence via SQLite.

Requirements:
    pip install pytelegrambotapi
Run:
    Fill TOKEN and ADMIN_IDS (list of Telegram numeric user ids for admins).
    Then run: python3 qovoq_bot.py
"""
from datetime import datetime, timedelta, date, timezone

import sqlite3
import time
from datetime import datetime, timedelta, date
import telebot
from telebot import types

# ===================== CONFIG =====================
TOKEN = "7735210198:AAGNuYmbHLYXd92bgKP4emksOZi3svWh0Ac"  # <--- BotFather token
ADMIN_IDS = [7630251636]  # <--- Bot administrator Telegram user IDs (int). Qo'shish mumkin.
# ==================================================

bot = telebot.TeleBot(TOKEN, parse_mode='HTML')

# ============= Database helpers =============
DB_FILE = "qovoq_bot.db"


def init_db():
    conn = sqlite3.connect(DB_FILE, check_same_thread=False)
    cur = conn.cursor()
    # users: registered users (telegram_id unique)
    cur.execute('''
    CREATE TABLE IF NOT EXISTS users (
        telegram_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        phone TEXT,
        registered_at TEXT
    )
    ''')
    # sessions: each /add entry (duration_hours as REAL, timestamp)
    cur.execute('''
    CREATE TABLE IF NOT EXISTS sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER,
        duration_hours REAL,
        note TEXT,
        timestamp TEXT,
        FOREIGN KEY (telegram_id) REFERENCES users(telegram_id)
    )
    ''')
    # admin_messages: messages from users to admin and replies
    cur.execute('''
    CREATE TABLE IF NOT EXISTS admin_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_id INTEGER,
        to_admin INTEGER,
        content TEXT,
        timestamp TEXT,
        replied INTEGER DEFAULT 0,
        reply_content TEXT
    )
    ''')
    conn.commit()
    return conn


conn = init_db()
cur = conn.cursor()


# ============= Utility functions =============
def register_user_if_missing(user):
    """
    Register basic user data if not in DB.
    user: telebot.types.User
    """
    cur.execute("SELECT telegram_id FROM users WHERE telegram_id = ?", (user.id,))
    if cur.fetchone() is None:
        fullname = (user.first_name or "") + (" " + user.last_name if user.last_name else "")
        cur.execute(
            "INSERT INTO users (telegram_id, username, full_name, phone, registered_at) VALUES (?, ?, ?, ?, ?)",
            (user.id, user.username or "", fullname.strip(), "", datetime.utcnow().isoformat())
        )
        conn.commit()


def add_session(telegram_id, hours, note=""):
    timestamp = datetime.utcnow().isoformat()
    cur.execute(
        "INSERT INTO sessions (telegram_id, duration_hours, note, timestamp) VALUES (?, ?, ?, ?)",
        (telegram_id, float(hours), note, timestamp)
    )
    conn.commit()


def get_user_count():
    cur.execute("SELECT COUNT(*) FROM users")
    return cur.fetchone()[0]


def get_user_by_id(tid):
    cur.execute("SELECT telegram_id, username, full_name, phone, registered_at FROM users WHERE telegram_id = ?", (tid,))
    return cur.fetchone()


def delete_user_by_id(tid):
    cur.execute("DELETE FROM users WHERE telegram_id = ?", (tid,))
    cur.execute("DELETE FROM sessions WHERE telegram_id = ?", (tid,))
    conn.commit()


def parse_float_safe(s):
    try:
        return float(s)
    except:
        return None


def start_of_day(dt):
    return datetime(dt.year, dt.month, dt.day)


def iso_to_dt(iso_str):
    try:
        return datetime.fromisoformat(iso_str)
    except:
        return datetime.strptime(iso_str, "%Y-%m-%dT%H:%M:%S.%f")


# ============= Commands: Start & Registration =============
@bot.message_handler(commands=['start'])
def cmd_start(msg):
    register_user_if_missing(msg.from_user)
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn_contact = types.KeyboardButton("📱 Ro'yxatdan o'tish (telefon bilan)", request_contact=True)
    btn_stats = types.KeyboardButton("📊 Mening natijalarim")
    btn_add = types.KeyboardButton("➕ Qovoq qo'shish")
    btn_contact_admin = types.KeyboardButton("✉️ Admin bilan bog'lanish")
    markup.add(btn_contact)
    markup.add(btn_add, btn_stats)
    markup.add(btn_contact_admin)
    bot.send_message(msg.chat.id,
                     "🎃 Salom! Qovoq usuli botiga xush kelibsiz.\n\n"
                     "Ro'yxatdan o'ting yoki boshlang:",
                     reply_markup=markup)


@bot.message_handler(content_types=['contact'])
def handle_contact(message):
    # Foydalanuvchi telefonni yubordi, ro'yxatga olinadi yoki yangilanadi
    contact = message.contact
    tid = message.from_user.id
    register_user_if_missing(message.from_user)
    # Update phone
    cur.execute("UPDATE users SET phone = ? WHERE telegram_id = ?", (contact.phone_number, tid))
    conn.commit()
    bot.reply_to(message, f"✅ Ro'yxatga olindingiz. Telefon: {contact.phone_number}\n"
                          f"Endi /help yoki menyuni ishlating.")


def register_user_if_missing(user):
    """
    Register basic user data if not in DB.
    user: telebot.types.User
    """
    cur.execute("SELECT telegram_id FROM users WHERE telegram_id = ?", (user.id,))
    if cur.fetchone() is None:
        fullname = (user.first_name or "") + (" " + user.last_name if user.last_name else "")
        cur.execute(
            "INSERT INTO users (telegram_id, username, full_name, phone, registered_at) VALUES (?, ?, ?, ?, ?)",
            (user.id, user.username or "", fullname.strip(), "", datetime.now(timezone.utc).isoformat())
        )
        conn.commit()


@bot.message_handler(commands=['help'])
def cmd_help(message):
    text = (
        "📚 <b>Buyruqlar</b>:\n"
        "/start - boshlash\n"
        "/add [soatlar] [izoh] - dars qo'shish (misol: /add 2 yoki /add 1.5 matematika)\n"
        "/stats - kunlik va oylik stats\n"
        "/myhistory - barcha seanslaringiz ro'yxati\n"
        "/profile - profil ko'rish (telefon, nom)\n"
        "\n<b>Adminlar uchun</b>:\n"
        "/admin_panel - admin panel\n"
        "/deluser &lt;telegram_id&gt; - foydalanuvchini o'chirish\n"
        "/msg_user &lt;telegram_id&gt; &lt;text&gt; - foydalanuvchiga xabar yuborish (admin)\n"
    )
    bot.send_message(message.chat.id, text)


@bot.message_handler(commands=['deluser'])
def cmd_deluser(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    args = message.text.split()
    if len(args) != 2:
        bot.reply_to(message, "Foydalanish: /deluser &lt;telegram_id&gt;")
        return


@bot.message_handler(commands=['msg_user'])
def cmd_msg_user(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, "Foydalanish: /msg_user <telegram_id> <matn>")
        return
    try:
        tid = int(parts[1])
    except:
        bot.reply_to(message, "⚠️ Telegram ID noto'g'ri.")
        return
    text = parts[2]
    try:
        bot.send_message(tid, f"📣 Admindan xabar:\n\n{text}")
        bot.reply_to(message, "Xabar yuborildi.")
    except Exception as e:
        bot.reply_to(message, f"Xatolik: {e}")


def send_msg_to_admin(message):
    register_user_if_missing(message.from_user)
    tid = message.from_user.id
    content = message.text
    ts = datetime.now(timezone.utc).isoformat()
    cur.execute("INSERT INTO admin_messages (from_id, to_admin, content, timestamp) VALUES (?, ?, ?, ?)",
                (tid, 0, content, ts))
    conn.commit()
    bot.reply_to(message, "✅ Xabaringiz qabul qilindi — adminlar uni ko'radi va javob beradi.")
    # notify all admins
    for admin in ADMIN_IDS:
        try:
            txt = f"📨 Yangi xabar ID:{cur.lastrowid}\nFrom: {tid}\nAt: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}\n\n{content}"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("↩️ Javob berish", callback_data=f"replymsg_{cur.lastrowid}"))
            bot.send_message(admin, txt, reply_markup=markup)
        except:
            pass


# ============= Adding qovoq entries =============
@bot.message_handler(commands=['add'])
def cmd_add(message):
    register_user_if_missing(message.from_user)
    args = message.text.split(maxsplit=2)
    if len(args) < 2:
        bot.reply_to(message, "⚠️ Foydalanish: /add 1.5 yoki /add 2 matematika")
        return
    hours = parse_float_safe(args[1])
    note = ""
    if len(args) == 3:
        note = args[2]
    if hours is None or hours <= 0:
        bot.reply_to(message, "⚠️ Iltimos, soatlarni son sifatida kiriting (masalan 1 yoki 1.5).")
        return
    add_session(message.from_user.id, hours, note)
    pumpkins = int(round(hours))  # qovoqlar soni (yaxlitlash)
    bot.reply_to(message, f"🎃 {pumpkins} ta qovoq qo'shildi! (Dur: {hours} soat). Izoh: {note}")


# Quick UI buttons handling for "➕ Qovoq qo'shish" interactive flow
@bot.message_handler(func=lambda m: m.text and m.text.startswith("➕"))
def quick_add_prompt(message):
    msg = bot.reply_to(message, "Necha soat dars qilding? (masalan: 1.5 yoki 2)\nAgar izoh qo'shmoqchi bo'lsang: 1.5 matematika")
    bot.register_next_step_handler(msg, quick_add_step)


def quick_add_step(message):
    text = message.text.strip()
    parts = text.split(maxsplit=1)
    hours = parse_float_safe(parts[0]) if parts else None
    note = parts[1] if len(parts) > 1 else ""
    if hours is None or hours <= 0:
        bot.reply_to(message, "⚠️ Noto'g'ri format. Iltimos, son kiriting, masalan: 1.5")
        return
    add_session(message.from_user.id, hours, note)
    pumpkins = int(round(hours))
    bot.reply_to(message, f"🎃 {pumpkins} ta qovoq qo'shildi! Jami sessiya: {hours} soat. Izoh: {note}")


# ============= Stats: daily and monthly =============
def compute_stats_for_user(telegram_id, start_dt, end_dt):
    cur.execute(
        "SELECT SUM(duration_hours), COUNT(*) FROM sessions WHERE telegram_id = ? AND timestamp >= ? AND timestamp <= ?",
        (telegram_id, start_dt.isoformat(), end_dt.isoformat())
    )
    row = cur.fetchone()
    total_hours = row[0] if row[0] is not None else 0.0
    sessions_count = row[1]
    pumpkins = int(round(total_hours))
    return {"hours": total_hours, "sessions": sessions_count, "pumpkins": pumpkins}


@bot.message_handler(commands=['stats'])
def cmd_stats(message):
    register_user_if_missing(message.from_user)
    tid = message.from_user.id
    now = datetime.utcnow()
    # daily: since start of UTC day
    sod = start_of_day(now)
    eod = sod + timedelta(days=1) - timedelta(seconds=1)
    daily = compute_stats_for_user(tid, sod, eod)
    # monthly: from start of month
    som = datetime(now.year, now.month, 1)
    next_month = (som.replace(day=28) + timedelta(days=4)).replace(day=1)  # trick to get first of next month
    eom = next_month - timedelta(seconds=1)
    monthly = compute_stats_for_user(tid, som, eom)
    text = (
        f"📅 <b>Kunlik natija</b> (UTC):\n"
        f"- Umumiy soat: {daily['hours']:.2f} soat\n"
        f"- Qovoqlar: {daily['pumpkins']} ta\n"
        f"- Sessiyalar soni: {daily['sessions']}\n\n"
        f"🗓️ <b>Oylik natija</b> (bu oy):\n"
        f"- Umumiy soat: {monthly['hours']:.2f} soat\n"
        f"- Qovoqlar: {monthly['pumpkins']} ta\n"
        f"- Sessiyalar soni: {monthly['sessions']}\n"
    )
    bot.send_message(message.chat.id, text)


@bot.message_handler(commands=['myhistory'])
def cmd_history(message):
    register_user_if_missing(message.from_user)
    tid = message.from_user.id
    cur.execute("SELECT id, duration_hours, note, timestamp FROM sessions WHERE telegram_id = ? ORDER BY timestamp DESC LIMIT 50",
                (tid,))
    rows = cur.fetchall()
    if not rows:
        bot.reply_to(message, "Sizda hali sessiyalar mavjud emas.")
        return
    lines = ["🧾 <b>So'nggi sessiyalar (oxirgi 50):</b>"]
    for r in rows:
        sid, hours, note, ts = r
        dt = iso_to_dt(ts)
        lines.append(f"{sid}. {hours:.2f} soat — {note or '-'} ({dt.strftime('%Y-%m-%d %H:%M')})")
    bot.send_message(message.chat.id, "\n".join(lines))


@bot.message_handler(commands=['profile'])
def cmd_profile(message):
    register_user_if_missing(message.from_user)
    tid = message.from_user.id
    user = get_user_by_id(tid)
    if not user:
        bot.reply_to(message, "Siz ro'yxatda topilmadingiz (xatolik). /start ni bosing.")
        return
    telegram_id, username, full_name, phone, reg = user
    bot.send_message(message.chat.id,
                     f"👤 Profil:\n- ID: {telegram_id}\n- Username: @{username}\n- Ism: {full_name}\n- Telefon: {phone or 'yo‘q'}\n- Ro'yxatga olingan: {reg}")


# ============= Admin-only commands =============
def is_admin(user_id):
    return user_id in ADMIN_IDS


@bot.message_handler(commands=['admin_panel'])
def cmd_admin_panel(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    # Build admin inline keyboard: stats, list users
    markup = types.InlineKeyboardMarkup()
    markup.add(types.InlineKeyboardButton("📊 Umumiy statistika", callback_data="admin_stats"))
    markup.add(types.InlineKeyboardButton("👥 Foydalanuvchilar ro'yxati", callback_data="admin_users"))
    markup.add(types.InlineKeyboardButton("📩 Javobsiz xabarlar", callback_data="admin_msgs"))
    bot.send_message(message.chat.id, "🔧 Admin panelga xush kelibsiz.", reply_markup=markup)


@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith("admin_"))
def handle_admin_callbacks(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Ruxsat yo'q")
        return
    data = call.data
    if data == "admin_stats":
        cur.execute("SELECT COUNT(*) FROM users")
        users_count = cur.fetchone()[0]
        cur.execute("SELECT SUM(duration_hours) FROM sessions")
        total_hours = cur.fetchone()[0] or 0.0
        total_pumpkins = int(round(total_hours))
        text = (f"📈 <b>Umumiy statistika</b>:\n"
                f"- Ro'yxatdan o'tgan foydalanuvchilar: {users_count}\n"
                f"- Umumiy dars soatlari: {total_hours:.2f}\n"
                f"- Umumiy qovoqlar (yaxlit): {total_pumpkins}\n")
        bot.send_message(call.message.chat.id, text)
        bot.answer_callback_query(call.id)
    elif data == "admin_users":
        cur.execute("SELECT telegram_id, username, full_name, phone, registered_at FROM users ORDER BY registered_at DESC LIMIT 200")
        rows = cur.fetchall()
        if not rows:
            bot.send_message(call.message.chat.id, "Foydalanuvchilar topilmadi.")
            bot.answer_callback_query(call.id)
            return
        # Paginate simple: send first 100 inline buttons?
        text_lines = ["👥 <b>Foydalanuvchilar:</b> (oxirgi 200)"]
        for r in rows:
            tid, username, full_name, phone, reg = r
            text_lines.append(f"{tid} — @{username} — {full_name} — {phone or '-'}")
        # Danger: long message; split into chunks of ~4000 chars
        text = "\n".join(text_lines)
        CHUNK = 3900
        for i in range(0, len(text), CHUNK):
            bot.send_message(call.message.chat.id, text[i:i + CHUNK])
        bot.answer_callback_query(call.id)
    elif data == "admin_msgs":
        cur.execute("SELECT id, from_id, content, timestamp, replied FROM admin_messages ORDER BY id DESC LIMIT 100")
        rows = cur.fetchall()
        if not rows:
            bot.send_message(call.message.chat.id, "✉️ Javobsiz xabarlar yo'q.")
            bot.answer_callback_query(call.id)
            return
        for r in rows:
            mid, from_id, content, ts, replied = r
            dt = iso_to_dt(ts)
            reply_flag = "✅" if replied else "❌"
            txt = f"ID:{mid} From:{from_id} At:{dt.strftime('%Y-%m-%d %H:%M')} Replied:{reply_flag}\n{content}"
            # add inline buttons to reply or forward
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("↩️ Javob berish", callback_data=f"replymsg_{mid}"))
            markup.add(types.InlineKeyboardButton("🗑 O'chirish", callback_data=f"delmsg_{mid}"))
            bot.send_message(call.message.chat.id, txt, reply_markup=markup)
        bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith("replymsg_"))
def callback_replymsg(call):
    if not is_admin(call.from_user.id):
        bot.answer_callback_query(call.id, "Ruxsat yo'q")
        return
    msg_id = int(call.data.split("_", 1)[1])
    # Ask admin for reply content via next step
    msg = bot.send_message(call.message.chat.id, f"ID {msg_id} uchun javob matnini kiriting:")
    bot.register_next_step_handler(msg, process_admin_reply, msg_id)
    bot.answer_callback_query(call.id)


def process_admin_reply(message, msg_id):
    # find message, send reply to original user
    cur.execute("SELECT from_id, content FROM admin_messages WHERE id = ?", (msg_id,))
    row = cur.fetchone()
    if not row:
        bot.reply_to(message, "Xato: xabar topilmadi.")
        return
    from_id, orig_content = row
    reply_text = message.text
    # mark replied
    cur.execute("UPDATE admin_messages SET replied = 1, reply_content = ? WHERE id = ?", (reply_text, msg_id))
    conn.commit()
    # send to user
    try:
        bot.send_message(from_id, f"📩 Admin javobi:\n{reply_text}")
        bot.reply_to(message, "Javob yuborildi.")
    except Exception as e:
        bot.reply_to(message, f"Xatolik yuborishda: {e}")


@bot.message_handler(commands=['deluser'])
def cmd_deluser(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    args = message.text.split()
    if len(args) != 2:
        bot.reply_to(message, "Foydalanish: /deluser <telegram_id>")
        return
    try:
        tid = int(args[1])
    except:
        bot.reply_to(message, "⚠️ Telegram ID butun son bo'lishi kerak.")
        return
    user = get_user_by_id(tid)
    if not user:
        bot.reply_to(message, "Foydalanuvchi topilmadi.")
        return
    delete_user_by_id(tid)
    bot.reply_to(message, f"✅ Foydalanuvchi {tid} o'chirildi (profil va sessiyalar).")
    # optionally notify the user
    try:
        bot.send_message(tid, "Siz admin tomonidan tizimdan o'chirildingiz.")
    except:
        pass


@bot.message_handler(commands=['msg_user'])
def cmd_msg_user(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        bot.reply_to(message, "Foydalanish: /msg_user <telegram_id> <matn>")
        return
    try:
        tid = int(parts[1])
    except:
        bot.reply_to(message, "⚠️ Telegram ID noto'g'ri.")
        return
    text = parts[2]
    try:
        bot.send_message(tid, f"📣 Admindan xabar:\n\n{text}")
        bot.reply_to(message, "Xabar yuborildi.")
    except Exception as e:
        bot.reply_to(message, f"Xatolik: {e}")


# ============= Admin <-> User messaging from user side =============
@bot.message_handler(func=lambda m: m.text and m.text.startswith("✉️"))
def quick_contact_admin(message):
    # if user presses menu "Admin bilan bog'lanish"
    prompt = bot.reply_to(message, "✉️ Adminga xabar yuboring (qisqacha):")
    bot.register_next_step_handler(prompt, send_msg_to_admin)


def send_msg_to_admin(message):
    register_user_if_missing(message.from_user)
    tid = message.from_user.id
    content = message.text
    ts = datetime.utcnow().isoformat()
    cur.execute("INSERT INTO admin_messages (from_id, to_admin, content, timestamp) VALUES (?, ?, ?, ?)",
                (tid, 0, content, ts))
    conn.commit()
    bot.reply_to(message, "✅ Xabaringiz qabul qilindi — adminlar uni ko'radi va javob beradi.")
    # notify all admins
    for admin in ADMIN_IDS:
        try:
            txt = f"📨 Yangi xabar ID:{cur.lastrowid}\nFrom: {tid}\nAt: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}\n\n{content}"
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("↩️ Javob berish", callback_data=f"replymsg_{cur.lastrowid}"))
            bot.send_message(admin, txt, reply_markup=markup)
        except:
            pass


# ============= Misc: export monthly leaderboard (admin) =============
@bot.message_handler(commands=['export_month'])
def cmd_export_month(message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⚠️ Bu buyruq faqat adminlar uchun.")
        return
    # Compute monthly totals per user for current month
    now = datetime.utcnow()
    som = datetime(now.year, now.month, 1)
    next_month = (som.replace(day=28) + timedelta(days=4)).replace(day=1)
    eom = next_month - timedelta(seconds=1)
    cur.execute('''
        SELECT u.telegram_id, u.username, u.full_name, u.phone, 
               IFNULL(SUM(s.duration_hours), 0) as total_hours, COUNT(s.id) as sessions
        FROM users u
        LEFT JOIN sessions s ON u.telegram_id = s.telegram_id AND s.timestamp >= ? AND s.timestamp <= ?
        GROUP BY u.telegram_id
        ORDER BY total_hours DESC
        LIMIT 200
    ''', (som.isoformat(), eom.isoformat()))
    rows = cur.fetchall()
    if not rows:
        bot.reply_to(message, "Hech qanday ma'lumot topilmadi.")
        return
    # Build CSV-like text
    lines = ["telegram_id,username,full_name,phone,total_hours,sessions"]
    for r in rows:
        tid, username, fullname, phone, total_hours, sessions = r
        lines.append(f"{tid},{username},{fullname},{phone},{total_hours:.2f},{sessions}")
    text = "\n".join(lines)
    # Send as file
    bot.send_message(message.chat.id, "Oylik leaderboard (CSV):")
    bot.send_document(message.chat.id, ("monthly_leaderboard.csv", text.encode('utf-8')))


# ============= Error handler and fallback =============
@bot.message_handler(func=lambda m: True, content_types=['text'])
def fallback_message(message):
    txt = message.text.strip().lower()
    # Allow simple natural responses
    if txt in ["salom", "assalomu alaykum", "hello", "hi"]:
        bot.reply_to(message, "Salom! /help menyusidan foydalaning yoki menyudagi tugmalardan birini bosing.")
        return
    if txt.startswith("/"):
        bot.reply_to(message, "Noma'lum buyruq. /help ni bosing.")
        return
    bot.reply_to(message, "Iltimos, buyruqlardan birini tanlang yoki /help bering.")


# ============= Run bot =============
if __name__ == "__main__":
    print("Qovoq Bot ishga tushdi...")
    try:
        bot.infinity_polling(timeout=60, long_polling_timeout=60)
    except KeyboardInterrupt:
        print("To'xtatildi.")
    except Exception as e:
        print("Xatolik:", e)