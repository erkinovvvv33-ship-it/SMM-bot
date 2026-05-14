import logging
import sqlite3
import os
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, types
from aiogram.types import ReplyKeyboardMarkup, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils import executor
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.contrib.fsm_storage.memory import MemoryStorage

# ================= ENV =================
load_dotenv()
API_TOKEN = os.getenv("BOT_TOKEN")
ADMINS = list(map(int, os.getenv("ADMINS").split(",")))

bot = Bot(token=API_TOKEN, parse_mode="HTML")
dp = Dispatcher(bot, storage=MemoryStorage())

logging.basicConfig(level=logging.INFO)

# ================= DATABASE =================
conn = sqlite3.connect("database.db")
cursor = conn.cursor()

cursor.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY)")
cursor.execute("CREATE TABLE IF NOT EXISTS movies (code TEXT PRIMARY KEY, description TEXT, file_id TEXT)")
cursor.execute("CREATE TABLE IF NOT EXISTS admins (user_id INTEGER PRIMARY KEY)")
cursor.execute("CREATE TABLE IF NOT EXISTS channels (id INTEGER PRIMARY KEY, link TEXT, type TEXT)")
conn.commit()

# ================= FUNCTIONS =================
def is_admin(user_id):
    return user_id in ADMINS or cursor.execute(
        "SELECT 1 FROM admins WHERE user_id=?", (user_id,)
    ).fetchone()

async def check_sub(user_id):
    cursor.execute("SELECT link FROM channels WHERE type='force_channel'")
    channels = cursor.fetchall()

    for ch in channels:
        try:
            member = await bot.get_chat_member(ch[0], user_id)
            if member.status in ["left", "kicked"]:
                return False
        except:
            return False
    return True

def sub_keyboard():
    kb = InlineKeyboardMarkup()
    
    cursor.execute("SELECT link,type FROM channels")
    data = cursor.fetchall()

    for link, typ in data:
        if typ == "force_channel":
            kb.add(InlineKeyboardButton("📢 Kanal", url=f"https://t.me/{link.replace('@','')}"))
        elif typ == "force_bot":
            kb.add(InlineKeyboardButton("🤖 Bot", url=f"https://t.me/{link.replace('@','')}"))

    kb.add(InlineKeyboardButton("✅ Tekshirish", callback_data="check_sub"))
    return kb

# ================= KEYBOARDS =================
def admin_menu():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("🎬 Kinolar", "👑 Adminlar")
    kb.add("📊 Statistika", "📡 Channels")
    kb.add("📨 Xabar yuborish")
    return kb

def movies_menu():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Kino qo‘shish", "❌ Kino o‘chirish")
    kb.add("📋 Kinolar ro‘yxati", "🔙 Orqaga")
    return kb

def channels_menu():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Kanal qo‘shish", "❌ Kanal o‘chirish")
    kb.add("📋 Kanallar", "🔙 Orqaga")
    return kb

def back_btn():
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("🔙 Orqaga")
    return kb

# ================= STATES =================
class AddMovie(StatesGroup):
    code = State()
    desc = State()
    video = State()

class DeleteMovie(StatesGroup):
    code = State()

class AddAdmin(StatesGroup):
    user_id = State()

class Broadcast(StatesGroup):
    message = State()

class AddChannel(StatesGroup):
    type = State()
    link = State()

# ================= START =================
@dp.message_handler(commands=['start'])
async def start(message: types.Message):
    user_id = message.from_user.id

    cursor.execute("INSERT OR IGNORE INTO users VALUES (?)", (user_id,))
    conn.commit()

    if not await check_sub(user_id):
        await message.answer("❗ Obuna bo‘ling", reply_markup=sub_keyboard())
        return

    if is_admin(user_id):
        await message.answer("Admin panel", reply_markup=admin_menu())
    else:
        await message.answer("Kino kodini yuboring 🎬")

# ================= CHECK BUTTON =================
@dp.callback_query_handler(lambda c: c.data == "check_sub")
async def check_button(call: types.CallbackQuery):
    if await check_sub(call.from_user.id):
        await call.message.delete()
        await call.message.answer("✅ Tasdiqlandi")
    else:
        await call.answer("❌ Hali obuna bo‘lmadingiz", show_alert=True)

# ================= USER SEARCH =================
@dp.message_handler(lambda msg: msg.text and msg.text.isdigit())
async def search_movie(message: types.Message):
    if not await check_sub(message.from_user.id):
        await message.answer("❗ Obuna bo‘ling", reply_markup=sub_keyboard())
        return

    movie = cursor.execute(
        "SELECT * FROM movies WHERE code=?", (message.text,)
    ).fetchone()

    if movie:
        await message.answer_video(movie[2], caption=movie[1])
    else:
        await message.answer("❌ Topilmadi")

# ================= BACK =================
@dp.message_handler(lambda msg: msg.text == "🔙 Orqaga")
async def back(message: types.Message, state: FSMContext):
    await state.finish()
    await message.answer("Menu", reply_markup=admin_menu())

# ================= MOVIES =================
@dp.message_handler(lambda msg: msg.text == "🎬 Kinolar")
async def movies(message: types.Message):
    if is_admin(message.from_user.id):
        await message.answer("Kinolar", reply_markup=movies_menu())

@dp.message_handler(lambda msg: msg.text == "➕ Kino qo‘shish")
async def add_movie(message: types.Message):
    await message.answer("Kod:", reply_markup=back_btn())
    await AddMovie.code.set()

@dp.message_handler(state=AddMovie.code)
async def movie_code(message: types.Message, state: FSMContext):
    await state.update_data(code=message.text)
    await message.answer("Tavsif:")
    await AddMovie.desc.set()

@dp.message_handler(state=AddMovie.desc)
async def movie_desc(message: types.Message, state: FSMContext):
    await state.update_data(desc=message.text)
    await message.answer("Video yubor:")
    await AddMovie.video.set()

@dp.message_handler(content_types=types.ContentType.VIDEO, state=AddMovie.video)
async def movie_video(message: types.Message, state: FSMContext):
    data = await state.get_data()

    cursor.execute(
        "INSERT OR REPLACE INTO movies VALUES (?,?,?)",
        (data['code'], data['desc'], message.video.file_id)
    )
    conn.commit()

    await message.answer("✅ Saqlandi", reply_markup=admin_menu())
    await state.finish()

# ================= DELETE =================
@dp.message_handler(lambda msg: msg.text == "❌ Kino o‘chirish")
async def delete_movie(message: types.Message):
    await message.answer("Kod:", reply_markup=back_btn())
    await DeleteMovie.code.set()

@dp.message_handler(state=DeleteMovie.code)
async def delete_code(message: types.Message, state: FSMContext):
    cursor.execute("DELETE FROM movies WHERE code=?", (message.text,))
    conn.commit()

    await message.answer("✅ O‘chirildi", reply_markup=admin_menu())
    await state.finish()

# ================= LIST =================
@dp.message_handler(lambda msg: msg.text == "📋 Kinolar ro‘yxati")
async def list_movies(message: types.Message):
    data = cursor.execute("SELECT code FROM movies").fetchall()
    await message.answer("\n".join([i[0] for i in data]) if data else "Bo‘sh")

# ================= ADMIN =================
@dp.message_handler(lambda msg: msg.text == "👑 Adminlar")
async def admins(message: types.Message):
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("➕ Admin qo‘shish", "🔙 Orqaga")
    await message.answer("Adminlar", reply_markup=kb)

@dp.message_handler(lambda msg: msg.text == "➕ Admin qo‘shish")
async def add_admin(message: types.Message):
    await message.answer("ID:", reply_markup=back_btn())
    await AddAdmin.user_id.set()

@dp.message_handler(state=AddAdmin.user_id)
async def save_admin(message: types.Message, state: FSMContext):
    count = cursor.execute("SELECT COUNT(*) FROM admins").fetchone()[0]
    if count >= 10:
        await message.answer("❌ Limit 10")
        return

    cursor.execute("INSERT OR IGNORE INTO admins VALUES (?)", (message.text,))
    conn.commit()

    await message.answer("✅ Qo‘shildi", reply_markup=admin_menu())
    await state.finish()

# ================= CHANNEL =================
@dp.message_handler(lambda msg: msg.text == "📡 Channels")
async def channels(message: types.Message):
    await message.answer("Kanallar", reply_markup=channels_menu())

@dp.message_handler(lambda msg: msg.text == "➕ Kanal qo‘shish")
async def add_channel(message: types.Message):
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("normal", "force_channel", "force_bot")
    await message.answer("Tur:", reply_markup=kb)
    await AddChannel.type.set()

@dp.message_handler(state=AddChannel.type)
async def ch_type(message: types.Message, state: FSMContext):
    await state.update_data(type=message.text)
    await message.answer("Link:")
    await AddChannel.link.set()

@dp.message_handler(state=AddChannel.link)
async def save_channel(message: types.Message, state: FSMContext):
    data = await state.get_data()

    cursor.execute(
        "INSERT INTO channels (link,type) VALUES (?,?)",
        (message.text, data['type'])
    )
    conn.commit()

    await message.answer("✅ Qo‘shildi", reply_markup=admin_menu())
    await state.finish()

# ================= BROADCAST =================
@dp.message_handler(lambda msg: msg.text == "📨 Xabar yuborish")
async def broadcast(message: types.Message):
    await message.answer("Xabar yubor:")
    await Broadcast.message.set()

@dp.message_handler(state=Broadcast.message, content_types=types.ContentTypes.ANY)
async def send_all(message: types.Message, state: FSMContext):
    users = cursor.execute("SELECT user_id FROM users").fetchall()

    ok, bad = 0, 0

    for user in users:
        try:
            await message.copy_to(user[0])
            ok += 1
        except:
            bad += 1

    await message.answer(f"✅ {ok}\n❌ {bad}", reply_markup=admin_menu())
    await state.finish()

# ================= RUN =================
if __name__ == "__main__":
    executor.start_polling(dp, skip_updates=True)