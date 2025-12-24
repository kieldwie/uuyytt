BYBIT ORDER HISTORY BOT v9 — БОЛЕЕ КРАСИВЫЙ И ИНФОРМАТИВНЫЙ ОТЧЁТ
==================================================================

Этот бот заточен под ваш формат XLSX Order History (как в примере):
- лист: USDⓢ_M_Perpetual_Futures
- заголовки в первой строке
- колонки: Time(UTC+8), Pair, Type, Fee, Realized PNL

Что добавили в v9:
- Итог PnL и Итог после комиссий
- Gross profit / Gross loss и Profit Factor
- Средняя/медианная сделка, средний win / средний loss
- Лучший/худший день, лучший месяц по прибыли
- Max Drawdown (по кривой PnL)
- Лучшая/худшая сделка (пара + дата)
- Серии: максимальная серия выигрышей/проигрышей
- Топ-5 и анти-топ-5 инструментов по PnL
- Графики: кривая PnL (equity), месячные бары (PnL + кол-во сделок)

Запуск (Windows / PowerShell):
cd C:\trade_report_bot_bybit_v9
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
notepad .env
python main.py

Команды:
- /start
- /version
- /myid

ADMIN_CHAT_ID:
- /myid -> "Этот chat_id"
- вставить число в .env -> ADMIN_CHAT_ID=...
- перезапустить бота

Если ранее светили токен — в BotFather сделайте /revoke и вставьте новый.
