from __future__ import annotations

import os
import uuid
import html
from pathlib import Path

from dotenv import load_dotenv
import telebot
from telebot.types import (
    InputMediaPhoto,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from services.bybit_parser import load_close_trades_xlsx
from services.metrics import compute_report
from services.report import make_report_png

VERSION = "v9.0"

load_dotenv()

# Убираем сломанные прокси, чтобы Telegram API не падал
if os.getenv("CLEAR_PROXIES", "1").strip() == "1":
    for k in ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
              "http_proxy", "https_proxy", "all_proxy", "no_proxy"]:
        os.environ.pop(k, None)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN or BOT_TOKEN.count(":") != 1:
    raise RuntimeError("BOT_TOKEN в .env неверный. Должен быть вида 123:ABC... (одна строка, без кавычек).")

ADMIN_CHAT_ID = 378163572
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

ROOT_DIR = Path(__file__).parent
ASSETS_DIR = ROOT_DIR / "assets"
UPLOAD_DIR = ROOT_DIR / "uploads"
REPORT_DIR = ROOT_DIR / "reports"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# =======================
# ОБЯЗАТЕЛЬНАЯ ПОДПИСКА
# =======================
# Вставь chat_id после того, как бот покажет их (см. / ниже).
REQUIRED_CHANNELS = [
    {
        "chat_id": -1001644656268,  # <-- сюда chat_id канала "Медведев" (будет вида -100123...)
        "title": "Медведев",
        "invite": "https://t.me/+Jyf5p1i0yp42ZmNi",
    },
    {
        "chat_id": -1001956005396,  # <-- сюда chat_id канала "Нестеров" (будет вида -100123...)
        "title": "Нестеров",
        "invite": "https://t.me/+5WMJ5V8OpCpmMjli",
    },
]

def subscribe_keyboard() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    for ch in REQUIRED_CHANNELS:
        kb.add(InlineKeyboardButton(f"Подписаться: {ch['title']}", url=ch["invite"]))
    kb.add(InlineKeyboardButton("✅ Проверить подписку", callback_data="check_sub"))
    return kb

def is_subscribed_all(user_id: int) -> bool:
    # если chat_id не заполнены — считаем что проверка не настроена
    for ch in REQUIRED_CHANNELS:
        if not isinstance(ch.get("chat_id"), int) or ch["chat_id"] == 0:
            return False

    for ch in REQUIRED_CHANNELS:
        try:
            m = bot.get_chat_member(ch["chat_id"], user_id)
            if m.status in ("left", "kicked"):
                return False
        except Exception:
            # если бот не админ / канал недоступен / ошибка доступа — не пускаем
            return False
    return True

def require_subscription_or_message(chat_id: int, user_id: int) -> bool:
    """True если доступ есть, иначе отправляет сообщение с кнопками и возвращает False."""
    if is_subscribed_all(user_id):
        return True
    bot.send_message(
        chat_id,
        "Чтобы получить итоги года, подпишись на оба канала ниже 👇\n"
        "После подписки нажми «Проверить подписку».",
        reply_markup=subscribe_keyboard()
    )
    return False

def send_start_pack(chat_id: int):
    # 1) текст
    bot.send_message(
        chat_id,
        "Привет! 👋\n\n"
        "Чтобы узнать свою статистику, следуй инструкции ниже.\n\n"
        "Как получить отчёт в два шага:\n"
        "1) В BingX экспортируй Order History в формате .xlsx\n"
        "2) Отправь файл сюда в чат\n\n"
        "В ответ я пришлю твою полную статистику за год.\n"
        "Если возникают сложности или проблемы — пиши мне: @nesterov_best"
    )

    # 2) альбом 1/2/3
    paths = None
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p1 = ASSETS_DIR / f"1{ext}"
        p2 = ASSETS_DIR / f"2{ext}"
        p3 = ASSETS_DIR / f"3{ext}"
        if p1.exists() and p2.exists() and p3.exists():
            paths = [p1, p2, p3]
            break

    if not paths:
        bot.send_message(
            chat_id,
            "⚠️ Не нашёл картинки в assets.\n"
            "Нужно: assets/1.png, assets/2.png, assets/3.png (или jpg)."
        )
        return

    files = [open(p, "rb") for p in paths]
    try:
        media = [
            InputMediaPhoto(
                files[0],
                caption=(
                    "Пример отчёта 👇\n\n"
                    "1) Выгрузи Order History (.xlsx)\n"
                    "2) Отправь файл сюда\n"
                    "3) Получишь постер со статистикой"
                )
            ),
            InputMediaPhoto(files[1]),
            InputMediaPhoto(files[2]),
        ]
        bot.send_media_group(chat_id, media)
    finally:
        for f in files:
            try:
                f.close()
            except:
                pass

@bot.callback_query_handler(func=lambda call: call.data == "check_sub")
def cb_check_sub(call):
    if is_subscribed_all(call.from_user.id):
        bot.answer_callback_query(call.id, "Подписка подтверждена ✅")
        send_start_pack(call.message.chat.id)
    else:
        bot.answer_callback_query(call.id, "Подписка не найдена ❌", show_alert=True)
        bot.send_message(
            call.message.chat.id,
            "Не вижу подписку на оба канала. Подпишись и нажми «Проверить подписку» ещё раз.",
            reply_markup=subscribe_keyboard()
        )

# =======================
# ПОМОЩНИК: УЗНАТЬ chat_id КАНАЛА
# =======================
# ==== ПОМОЩНИК: получить chat_id закрытого канала ====
# 1) Перешли в бота любое сообщение из канала (если пересылка разрешена) — бот ответит ID.
@bot.message_handler(
    func=lambda m: getattr(m, "forward_from_chat", None) is not None,
    content_types=["text", "photo", "document", "video", "audio", "voice", "sticker"]
)
def forwarded_chat_id_helper(message):
    ch = message.forward_from_chat
    bot.send_message(
        message.chat.id,
        f"ID канала: <code>{ch.id}</code>\nНазвание: {html.escape(ch.title or '')}",
        parse_mode="HTML"
    )

# 2) Если пересылка запрещена (Защита контента), просто опубликуй ЛЮБОЙ пост в канале —
# бот поймает channel_post и пришлёт ID тебе в ADMIN_CHAT_ID (или выведет в лог).
@bot.channel_post_handler(func=lambda m: True)
def channel_post_id_helper(message):
    txt = f"ID канала: <code>{message.chat.id}</code>\nНазвание: {html.escape(message.chat.title or '')}"
    if ADMIN_CHAT_ID:
        bot.send_message(ADMIN_CHAT_ID, txt, parse_mode="HTML")
    else:
        print("CHANNEL:", message.chat.id, message.chat.title)


@bot.message_handler(commands=["start"])
def start(message):
    # СНАЧАЛА проверка подписки
    if not require_subscription_or_message(message.chat.id, message.from_user.id):
        return
    send_start_pack(message.chat.id)

@bot.message_handler(commands=["version"])
def version(message):
    bot.send_message(message.chat.id, f"Версия бота: {VERSION}")

@bot.message_handler(commands=["myid"])
def myid(message):
    bot.send_message(message.chat.id, f"Ваш user_id: {message.from_user.id}\nЭтот chat_id: {message.chat.id}")

@bot.message_handler(content_types=["document"])
def handle_doc(message):
    # СНАЧАЛА проверка подписки
    if not require_subscription_or_message(message.chat.id, message.from_user.id):
        return

    doc = message.document
    if not doc or not doc.file_name:
        return

    if not doc.file_name.lower().endswith((".xlsx", ".xlsm")):
        bot.send_message(message.chat.id, "Пожалуйста, пришлите файл Excel .xlsx (не CSV).")
        return

    uniq = uuid.uuid4().hex
    local_path = UPLOAD_DIR / f"{uniq}_{doc.file_name}"

    # скачать
    try:
        file_info = bot.get_file(doc.file_id)
        downloaded = bot.download_file(file_info.file_path)
        with open(local_path, "wb") as f:
            f.write(downloaded)
    except Exception as e:
        bot.send_message(message.chat.id, f"Не смог скачать файл: {e}")
        return

    # обработать + сделать картинку
    try:
        _, trades, sheet_name = load_close_trades_xlsx(str(local_path))
        report = compute_report(trades)

        report_path = REPORT_DIR / f"report_{uniq}.png"
        make_report_png(metrics=report, out_path=str(report_path), title="Отчёт по трейдингу")
    except Exception as e:
        bot.send_message(message.chat.id, f"Ошибка обработки файла:\n{e}")
        try:
            local_path.unlink(missing_ok=True)
        except Exception:
            pass
        return

    # --- финальное сообщение пользователю ---
    try:
        fees = abs(float(report.total_fees))
    except Exception:
        fees = 0.0
    save = fees * 0.20

    caption_user = (
    "Твой отчёт готов ✅\n\n"
    "Сколько комиссий ты заплатил за этот год?\n\n"
    f"За год ты заплатил комиссий на сумму {fees:,.2f}$!\n\n"
    f"С моей персональной скидкой на комиссию твой депозит сейчас был больше как минимум на {save:,.2f}$!\n\n"
    "Хочешь скидку на комиссии? Напиши мне - @nesterov_best"
).replace(",", " ")


    # отправить пользователю
    try:
        with open(report_path, "rb") as photo:
            bot.send_photo(message.chat.id, photo, caption=caption_user)
    except Exception as e:
        bot.send_message(message.chat.id, f"Не смог отправить отчёт: {e}")

    # --- отправить админу (кликабельное имя) ---
    if ADMIN_CHAT_ID:
        try:
            safe_name = html.escape(message.from_user.first_name or "Пользователь")
            mention = f'<a href="tg://user?id={message.from_user.id}">{safe_name}</a>'
            username = f"@{message.from_user.username}" if message.from_user.username else "нет"
            caption_admin = (
                f"Новая загрузка от {mention}\n"
                f"Username: {username}\n"
                f"Файл: {doc.file_name}\n"
                f"Сделок: {report.closed_deals}, PnL: {report.net_pnl:.2f}"
            )
            with open(report_path, "rb") as photo:
                bot.send_photo(ADMIN_CHAT_ID, photo, caption=caption_admin, parse_mode="HTML")
        except Exception as e:
            print("ADMIN SEND ERROR:", e)

    # чистим файлы (важно для маленького диска на хостинге)
    try:
        local_path.unlink(missing_ok=True)
    except Exception:
        pass
    try:
        report_path.unlink(missing_ok=True)
    except Exception:
        pass


if __name__ == "__main__":
    print(f"Бот запущен ({VERSION}). CTRL+C чтобы остановить.")
    bot.infinity_polling(skip_pending=True)
