import asyncio
import json
from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import ContentType, Message, CallbackQuery
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup

API_TOKEN = "8311887323:AAG9CiNBqdIOZ3jC9sK4yvHrAL9TKiCy2iI"
DATA_FILE = "image_stats.json"
MIN_FILE = "min_daily.json"

# ---------- Инициализация ----------
bot = Bot(token=API_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ---------- FSM для установки минимума ----------
class MinPhotoState(StatesGroup):
    waiting_for_min = State()

# ---------- Работа с JSON ----------
def load_json(file):
    try:
        with open(file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return {}
            return data
    except:
        return {}

def save_json(file, data):
    with open(file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

stats = load_json(DATA_FILE)
min_daily = load_json(MIN_FILE)

# ---------- Главная клавиатура ----------
def main_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Показать статистику", callback_data="show_stats")],
        [InlineKeyboardButton(text="⚙️ Установить минимум", callback_data="set_min")]
    ])
    return keyboard

# ---------- Старт ----------
@dp.message(Command("start"))
async def start(message: Message):
    await message.reply(
        "Привет! Я считаю фото в группе.\nВыберите действие:",
        reply_markup=main_keyboard()
    )

# ---------- Кнопки ----------
@dp.callback_query(lambda c: c.data == "show_stats")
async def show_stats(call: CallbackQuery):
    chat_id = str(call.message.chat.id)
    chat_stats = stats.get(chat_id, {})
    if not isinstance(chat_stats, dict):
        chat_stats = {}
        stats[chat_id] = chat_stats

    today = datetime.now().strftime("%Y-%m-%d")
    if not chat_stats:
        await call.message.answer("Пока нет статистики.")
        return

    text = f"📊 Статистика за сегодня ({today}):\n"
    min_photos = min_daily.get(chat_id, 0)

    for user_id, data in chat_stats.items():
        name = data.get("name", "Unknown")
        count = data.get(today, 0)
        warning = " ⚠️" if min_photos and count < min_photos else ""
        text += f"{name} — {count} фото{warning}\n"

    await call.message.answer(text)

@dp.callback_query(lambda c: c.data == "set_min")
async def set_min_cmd(call: CallbackQuery, state: FSMContext):
    await call.message.answer("Введите минимальное количество фото за день:")
    await state.set_state(MinPhotoState.waiting_for_min)

@dp.message(MinPhotoState.waiting_for_min)
async def process_min(message: Message, state: FSMContext):
    chat_id = str(message.chat.id)
    if not message.text.isdigit():
        await message.reply("Пожалуйста, введите число.")
        return

    min_photos = int(message.text)
    min_daily[chat_id] = min_photos
    save_json(MIN_FILE, min_daily)
    await message.reply(f"Минимум фото за день установлен: {min_photos}", reply_markup=main_keyboard())
    await state.clear()

# ---------- Обработка фото ----------
@dp.message(lambda m: m.content_type == ContentType.PHOTO)
async def photo_handler(message: Message):
    if message.chat.type == "private":
        return

    chat_id = str(message.chat.id)
    user_id = str(message.from_user.id)
    today = datetime.now().strftime("%Y-%m-%d")

    if chat_id not in stats or not isinstance(stats[chat_id], dict):
        stats[chat_id] = {}
    chat_stats = stats[chat_id]

    if user_id not in chat_stats or not isinstance(chat_stats.get(user_id, {}), dict):
        chat_stats[user_id] = {}

    user_stats = chat_stats[user_id]
    user_stats["name"] = message.from_user.full_name
    user_stats[today] = user_stats.get(today, 0) + 1

    save_json(DATA_FILE, stats)

# ---------- Ежедневная проверка ----------
async def daily_check():
    while True:
        now = datetime.now()
        next_run = datetime.combine(now.date(), datetime.min.time()) + timedelta(days=1, hours=23, minutes=59)
        wait_seconds = (next_run - now).total_seconds()
        await asyncio.sleep(wait_seconds)

        today = datetime.now().strftime("%Y-%m-%d")
        for chat_id, chat_stats in stats.items():
            if not isinstance(chat_stats, dict):
                stats[chat_id] = {}
                chat_stats = stats[chat_id]

            min_photos = min_daily.get(chat_id, 0)
            message_text = f"📢 Итоги за {today}:\n"
            alert_needed = False

            for user_id, data in chat_stats.items():
                name = data.get("name", "Unknown")
                count = data.get(today, 0)
                if min_photos and count < min_photos:
                    message_text += f"{name} — {count} фото ⚠️\n"
                    alert_needed = True
                else:
                    message_text += f"{name} — {count} фото\n"

            if alert_needed:
                try:
                    await bot.send_message(chat_id=int(chat_id), text=message_text)
                except:
                    pass

        # Сброс статистики на новый день
        for chat_id, chat_stats in stats.items():
            if not isinstance(chat_stats, dict):
                stats[chat_id] = {}
                chat_stats = stats[chat_id]
            for user_id in list(chat_stats.keys()):
                chat_stats[user_id] = {"name": chat_stats[user_id].get("name", "Unknown")}

        save_json(DATA_FILE, stats)

# ---------- Запуск ----------
if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.create_task(daily_check())
    asyncio.run(dp.start_polling(bot))
