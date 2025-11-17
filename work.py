import logging
from telegram import (
    Update,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    ContextTypes,
)
from telegram.ext import filters
from datetime import datetime
import sqlite3
import os
import json
from threading import Thread
import time

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', 
    level=logging.INFO,
    handlers=[
        logging.FileHandler('bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Конфигурация
BOT_TOKEN = "8573137520:AAEX6258qTeVs3H9Ps_4-siDaHdR3nDX6VY"
ADMIN_ID = 7910337669
OWNER_SHARE = 0.30  # 30% доля владельца

# Состояния для разговоров
NAME, AGE, EXPERIENCE, WORK_TIME = range(4)
PAYOUT_AMOUNT, PAYOUT_SOURCE, PAYOUT_PHONE, PAYOUT_BANK, PAYOUT_CARD_OWNER, PAYOUT_BAD_INTENT, PAYOUT_TRANSFER = range(7)

# Инициализация базы данных
def init_db():
    conn = sqlite3.connect('team.db', check_same_thread=False)
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            age INTEGER,
            experience TEXT,
            work_time TEXT,
            status TEXT DEFAULT 'pending',
            join_date TEXT,
            total_works INTEGER DEFAULT 0,
            total_payouts INTEGER DEFAULT 0,
            total_earned REAL DEFAULT 0,
            created_at TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS payouts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            net_amount REAL,
            owner_share REAL,
            source_text TEXT,
            phone TEXT,
            bank TEXT,
            card_owner TEXT,
            bad_intent_file_id TEXT,
            transfer_file_id TEXT,
            status TEXT DEFAULT 'pending',
            request_date TEXT,
            approved_date TEXT,
            completed_date TEXT,
            admin_id INTEGER
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            worker_id INTEGER,
            review_text TEXT,
            created_by INTEGER,
            created_at TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS admin_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            action TEXT,
            target_user_id INTEGER,
            details TEXT,
            created_at TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            message TEXT,
            is_read INTEGER DEFAULT 0,
            created_at TEXT
        )
    ''')
    
    conn.commit()
    conn.close()

# Утилиты для базы данных
def get_db_connection():
    conn = sqlite3.connect('team.db', check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

# Проверка статуса пользователя
def get_user_status(user_id: int) -> str:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT status FROM users WHERE user_id = ?', (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if user:
        return user['status']
    return 'none'

# Получение данных пользователя
def get_user_data(user_id: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    user = cursor.fetchone()
    conn.close()
    return user

# Логирование действий
def log_admin_action(admin_id: int, action: str, target_user_id: int = None, details: str = ""):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO admin_logs (admin_id, action, target_user_id, details, created_at)
        VALUES (?, ?, ?, ?, ?)
    ''', (admin_id, action, target_user_id, details, datetime.now().isoformat()))
    conn.commit()
    conn.close()
    logger.info(f"Admin action: {admin_id} - {action} - Target: {target_user_id} - {details}")

# Уведомления для админа
async def send_admin_notification(context: ContextTypes.DEFAULT_TYPE, message: str):
    try:
        await context.bot.send_message(ADMIN_ID, f"🔔 {message}")
        
        # Сохраняем уведомление в базу
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO notifications (admin_id, message, created_at)
            VALUES (?, ?, ?)
        ''', (ADMIN_ID, message, datetime.now().isoformat()))
        conn.commit()
        conn.close()
    except Exception as e:
        logger.error(f"Failed to send admin notification: {e}")

# Проверка прав администратора
def is_admin(user_id: int) -> bool:
    return user_id == ADMIN_ID

# Команда старт
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    
    if is_admin(user_id):
        await show_admin_panel(update, context)
    else:
        user_status = get_user_status(user_id)
        
        if user_status == 'accepted':
            await show_user_menu(update, context)
        elif user_status == 'pending':
            await show_pending_menu(update, context)
        else:
            await show_new_user_menu(update, context)

# Меню для новых пользователей
async def show_new_user_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [['📋 Подать заявку']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    if update.message:
        await update.message.reply_text(
            '👋 Добро пожаловать! Для работы в нашей команде необходимо подать заявку.',
            reply_markup=reply_markup
        )
    else:
        await update.callback_query.edit_message_text(
            '👋 Добро пожаловать! Для работы в нашей команде необходимо подать заявку.',
            reply_markup=reply_markup
        )

# Меню для пользователей с pending статусом
async def show_pending_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [['📋 Подать заявку']]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    if update.message:
        await update.message.reply_text(
            '⏳ Ваша заявка находится на рассмотрении. Ожидайте решения администратора.',
            reply_markup=reply_markup
        )
    else:
        await update.callback_query.edit_message_text(
            '⏳ Ваша заявка находится на рассмотрении. Ожидайте решения администратора.',
            reply_markup=reply_markup
        )

# Меню для принятых пользователей
async def show_user_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ['👤 Мой профиль', '📦 Мануал'],
        ['💵 Заявка на выплату']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    if update.message:
        await update.message.reply_text(
            '🎉 Добро пожаловать в команду! Выберите опцию:',
            reply_markup=reply_markup
        )
    else:
        await update.callback_query.edit_message_text(
            '🎉 Добро пожаловать в команду! Выберите опцию:',
            reply_markup=reply_markup
        )

# Функция для отправки меню пользователю по ID (без update)
async def send_user_menu_to_user(context: ContextTypes.DEFAULT_TYPE, user_id: int):
    keyboard = [
        ['👤 Мой профиль', '📦 Мануал'],
        ['💵 Заявка на выплату']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    try:
        await context.bot.send_message(
            user_id,
            '🎉 Добро пожаловать в команду! Ваша заявка была принята. Теперь вы можете работать и запрашивать выплаты! Выберите опцию:',
            reply_markup=reply_markup
        )
    except Exception as e:
        logger.error(f"Failed to send menu to user {user_id}: {e}")

# Подача заявки
async def application_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    
    # Проверяем, есть ли уже заявка у пользователя
    existing_user = get_user_data(user_id)
    if existing_user and existing_user['status'] == 'pending':
        await update.message.reply_text('❌ У вас уже есть активная заявка на рассмотрении.')
        await show_pending_menu(update, context)
        return ConversationHandler.END
    
    await update.message.reply_text(
        '📝 Заполните анкету для вступления в команду:\n\nВведите ваше имя:',
        reply_markup=ReplyKeyboardRemove()
    )
    return NAME

async def application_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['name'] = update.message.text
    await update.message.reply_text('Введите ваш возраст:')
    return AGE

async def application_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        age = int(update.message.text)
        if age < 14 or age > 100:
            await update.message.reply_text('❌ Введите реальный возраст (14-100):')
            return AGE
        context.user_data['age'] = age
        await update.message.reply_text('Расскажите о вашем опыте работы:')
        return EXPERIENCE
    except ValueError:
        await update.message.reply_text('❌ Введите число для возраста:')
        return AGE

async def application_experience(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['experience'] = update.message.text
    await update.message.reply_text('Укажите ваше доступное время работы:')
    return WORK_TIME

async def application_work_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_data = context.user_data
    user_id = update.effective_user.id
    
    # Сохранение в БД
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Проверяем, существует ли уже пользователь
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    existing_user = cursor.fetchone()
    
    if existing_user:
        # Обновляем существующую запись
        cursor.execute('''
            UPDATE users 
            SET username = ?, full_name = ?, age = ?, experience = ?, work_time = ?, status = ?, created_at = ?
            WHERE user_id = ?
        ''', (
            update.effective_user.username,
            user_data['name'],
            user_data['age'],
            user_data['experience'],
            update.message.text,
            'pending',
            datetime.now().isoformat(),
            user_id
        ))
    else:
        # Создаем новую запись
        cursor.execute('''
            INSERT INTO users 
            (user_id, username, full_name, age, experience, work_time, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            user_id,
            update.effective_user.username,
            user_data['name'],
            user_data['age'],
            user_data['experience'],
            update.message.text,
            'pending',
            datetime.now().isoformat()
        ))
    
    conn.commit()
    conn.close()
    
    # Уведомление админу
    await send_admin_notification(
        context, 
        f"Новая заявка!\n👤 {user_data['name']} ({user_id})\n📅 Возраст: {user_data['age']}"
    )
    
    await update.message.reply_text('✅ Заявка отправлена на рассмотрение! Ожидайте решения администратора.')
    await show_pending_menu(update, context)
    return ConversationHandler.END

# Просмотр профиля
async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user = get_user_data(user_id)
    
    if user:
        join_date = datetime.fromisoformat(user['join_date']) if user['join_date'] else datetime.now()
        days_in_team = (datetime.now() - join_date).days if user['join_date'] else 0
        
        status_emoji = "✅" if user['status'] == 'accepted' else "⏳" if user['status'] == 'pending' else "❌"
        
        profile_text = f"""
👤 Ваш профиль:
├ ID: {user['user_id']}
├ Имя: {user['full_name']}
├ Возраст: {user['age']}
├ Статус: {status_emoji} {user['status']}
├ В команде: {days_in_team} дн.
├ Выполнено работ: {user['total_works']}
├ Выплат: {user['total_payouts']}
└ Заработано: {user['total_earned']:.2f} ₽
        """
        await update.message.reply_text(profile_text)
    else:
        await update.message.reply_text('❌ Профиль не найден. Подайте заявку!')

# Заявка на выплату - начинаем процесс
async def payout_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    
    # Проверяем статус пользователя
    user_status = get_user_status(user_id)
    if user_status != 'accepted':
        await update.message.reply_text('❌ Только принятые участники могут запрашивать выплаты!')
        return ConversationHandler.END
    
    await update.message.reply_text(
        '💵 Заявка на выплату\n\nВведите сумму выплаты (в рублях):',
        reply_markup=ReplyKeyboardRemove()
    )
    return PAYOUT_AMOUNT

async def payout_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        amount = float(update.message.text)
        if amount <= 0:
            await update.message.reply_text('❌ Сумма должна быть больше 0!')
            return PAYOUT_AMOUNT
        
        # Рассчитываем суммы с учетом доли владельца
        owner_share = amount * OWNER_SHARE
        net_amount = amount - owner_share
        
        context.user_data['payout_amount'] = amount
        context.user_data['owner_share'] = owner_share
        context.user_data['net_amount'] = net_amount
        
        await update.message.reply_text(
            f'💰 Сумма выплаты: {amount:.2f} ₽\n'
            f'👑 Доля владельца ({OWNER_SHARE*100}%): {owner_share:.2f} ₽\n'
            f'💸 Ваша доля: {net_amount:.2f} ₽\n\n'
            f'📝 Укажите источник (где нашли работу):'
        )
        return PAYOUT_SOURCE
    except ValueError:
        await update.message.reply_text('❌ Введите корректную сумму!')
        return PAYOUT_AMOUNT

async def payout_source(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['source_text'] = update.message.text
    await update.message.reply_text('📱 Введите номер телефона для перевода:')
    return PAYOUT_PHONE

async def payout_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['phone'] = update.message.text
    await update.message.reply_text('🏦 Введите название банка:')
    return PAYOUT_BANK

async def payout_bank(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['bank'] = update.message.text
    await update.message.reply_text('👤 Введите ФИО владельца карты:')
    return PAYOUT_CARD_OWNER

async def payout_card_owner(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data['card_owner'] = update.message.text
    await update.message.reply_text('📸 Прикрепите скриншот плохих намерений (фото):')
    return PAYOUT_BAD_INTENT

async def payout_bad_intent(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.message.photo:
        await update.message.reply_text('❌ Пожалуйста, отправьте скриншот в виде фото!')
        return PAYOUT_BAD_INTENT
    
    context.user_data['bad_intent_file_id'] = update.message.photo[-1].file_id
    await update.message.reply_text('📸 Прикрепите скриншот перевода (фото):')
    return PAYOUT_TRANSFER

async def payout_transfer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.message.photo:
        await update.message.reply_text('❌ Пожалуйста, отправьте скриншот в виде фото!')
        return PAYOUT_TRANSFER
    
    # Сохранение заявки в БД
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO payouts 
        (user_id, amount, net_amount, owner_share, source_text, phone, bank, card_owner, bad_intent_file_id, transfer_file_id, request_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        update.effective_user.id,
        context.user_data['payout_amount'],
        context.user_data['net_amount'],
        context.user_data['owner_share'],
        context.user_data['source_text'],
        context.user_data['phone'],
        context.user_data['bank'],
        context.user_data['card_owner'],
        context.user_data['bad_intent_file_id'],
        update.message.photo[-1].file_id,
        datetime.now().isoformat()
    ))
    payout_id = cursor.lastrowid
    
    # Получаем информацию о пользователе
    cursor.execute('SELECT full_name FROM users WHERE user_id = ?', (update.effective_user.id,))
    user = cursor.fetchone()
    conn.commit()
    conn.close()
    
    # Уведомление админу
    await send_admin_notification(
        context,
        f"Новая заявка на выплату!\n"
        f"👤 {user['full_name']} ({update.effective_user.id})\n"
        f"💵 Сумма: {context.user_data['payout_amount']:.2f} ₽\n"
        f"💸 Чистая: {context.user_data['net_amount']:.2f} ₽\n"
        f"👑 Доля владельца: {context.user_data['owner_share']:.2f} ₽\n"
        f"📋 ID заявки: {payout_id}"
    )
    
    await update.message.reply_text('✅ Заявка на выплату отправлена! Администратор рассмотрит её в ближайшее время.')
    # Убираем лишнее сообщение с меню - возвращаемся в обычный режим
    return ConversationHandler.END

# Мануал
async def show_manual(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    manual_text = f"""
📚 Мануал для работы:

1. Подача заявки - заполните анкету для вступления в команду
2. Работа - после принятия в команду идите на любую площадку знакомств(Nekto mi, Дв)
3. Берете материалы с чата, притворяетесь любой девочкой, находите педофила
4. Перенаправляете педофила в телеграмм, делаем скриншот доказательств того, что он педофил и кидаете их юзы админу
5. После этого, получаете личные данные педофила и требуете с него деньги, иначе на него полетитт донос полицию
6. После того как педофил согласился перевести сумму вы берете у админа реквезиты для перевода и отправляете их педофилу и прости в комментарии указать свой телеграмм айди что бы не запутаться в переводе
7. После того как он отправил деньги делаете заявку на выплату
8. Отчетность - предоставляйте скриншоты выполненной работы
9. Выплаты - запрашивайте выплаты за выполненные работы

📋 Правила:
- Качественно выполняйте работу
- Соблюдайте сроки
- Предоставляйте четкие скриншоты
- Не спамьте администратора

💰 Выплаты: 
- Производятся каждую пятницу
- Доля владельца команды: {OWNER_SHARE*100}%
- Вы получаете: {(1-OWNER_SHARE)*100}% от суммы
- Все суммы указываются в рублях

⚠️ Для заявки на выплату потребуется:
- Сумма выплаты (в рублях)
- Источник (где нашли работу)
- Номер телефона для перевода
- Банк получателя
- ФИО владельца карты
- Скриншот плохих намерений
- Скриншот перевода

Админ - @MARLBERO_5
    """
    await update.message.reply_text(manual_text)

# Админ-панель
async def show_admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = [
        ['📊 Статистика', '👥 Список работников'],
        ['📨 Заявки на вступление', '💳 Заявки на выплаты'],
        ['✅ Подтвержденные выплаты', '💰 Оплаченные выплаты'],
        ['🚫 Выгнать из команды', '📋 Уведомления'],
        ['📝 Логи действий']
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    if update.message:
        await update.message.reply_text(
            '👨‍💼 Панель администратора:',
            reply_markup=reply_markup
        )
    else:
        await update.callback_query.edit_message_text(
            '👨‍💼 Панель администратора:',
            reply_markup=reply_markup
        )

# Статистика для админа
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Общая статистика
    cursor.execute('SELECT COUNT(*) FROM users WHERE status = "accepted"')
    result = cursor.fetchone()
    accepted_users = result[0] if result else 0
    
    cursor.execute('SELECT COUNT(*) FROM users WHERE status = "pending"')
    result = cursor.fetchone()
    pending_users = result[0] if result else 0
    
    cursor.execute('SELECT COUNT(*) FROM payouts WHERE status = "pending"')
    result = cursor.fetchone()
    pending_payouts = result[0] if result else 0
    
    cursor.execute('SELECT COUNT(*) FROM payouts WHERE status = "approved"')
    result = cursor.fetchone()
    approved_payouts = result[0] if result else 0
    
    cursor.execute('SELECT COUNT(*) FROM payouts WHERE status = "completed"')
    result = cursor.fetchone()
    completed_payouts = result[0] if result else 0
    
    cursor.execute('SELECT SUM(amount) FROM payouts WHERE status = "completed"')
    result = cursor.fetchone()
    total_paid = float(result[0]) if result and result[0] else 0.0
    
    cursor.execute('SELECT SUM(net_amount) FROM payouts WHERE status = "completed"')
    result = cursor.fetchone()
    total_net = float(result[0]) if result and result[0] else 0.0
    
    cursor.execute('SELECT SUM(owner_share) FROM payouts WHERE status = "completed"')
    result = cursor.fetchone()
    total_owner = float(result[0]) if result and result[0] else 0.0
    
    cursor.execute('SELECT SUM(total_earned) FROM users WHERE status = "accepted"')
    result = cursor.fetchone()
    total_earned = float(result[0]) if result and result[0] else 0.0
    
    # Получаем общее количество пользователей
    cursor.execute('SELECT COUNT(*) FROM users')
    result = cursor.fetchone()
    total_users = result[0] if result else 0
    
    stats_text = f"""
📊 Статистика системы:

👥 Пользователи:
├ Всего: {total_users}
├ Принятые: {accepted_users}
├ Ожидают решения: {pending_users}
└ Отклоненные: {total_users - accepted_users - pending_users}

💰 Финансы:
├ Ожидают выплат: {pending_payouts}
├ Одобренные выплаты: {approved_payouts}
├ Завершенные выплаты: {completed_payouts}
├ Выплачено всего: {total_paid:.2f} ₽
├ Выплачено работникам: {total_net:.2f} ₽
├ Доля владельца: {total_owner:.2f} ₽
└ Заработано: {total_earned:.2f} ₽

⚡ Система работает стабильно
    """
    
    await update.message.reply_text(stats_text)
    conn.close()
    log_admin_action(update.effective_user.id, "viewed_stats")

# Список работников для админа
async def admin_workers_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT user_id, username, full_name, status, total_works, total_earned 
        FROM users 
        ORDER BY status, user_id
    ''')
    workers = cursor.fetchall()
    conn.close()
    
    if not workers:
        await update.message.reply_text('❌ Нет пользователей в системе')
        return
    
    text = "👥 Список пользователей:\n\n"
    for worker in workers:
        status_emoji = "✅" if worker['status'] == 'accepted' else "⏳" if worker['status'] == 'pending' else "❌"
        username = f"@{worker['username']}" if worker['username'] else "нет username"
        text += f"{status_emoji} {worker['full_name']} ({username})\n"
        text += f"   ID: {worker['user_id']} | Работ: {worker['total_works']} | Заработано: {worker['total_earned']:.2f} ₽\n\n"
    
    # Разбиваем сообщение если слишком длинное
    if len(text) > 4000:
        parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for part in parts:
            await update.message.reply_text(part)
    else:
        await update.message.reply_text(text)
    
    log_admin_action(update.effective_user.id, "viewed_workers_list")

# Заявки на вступление для админа
async def admin_applications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE status = "pending"')
    applications = cursor.fetchall()
    conn.close()
    
    if not applications:
        await update.message.reply_text('✅ Нет новых заявок на рассмотрение')
        return
    
    for app in applications:
        keyboard = [
            [
                InlineKeyboardButton("✅ Принять", callback_data=f'accept_{app["user_id"]}'),
                InlineKeyboardButton("❌ Отклонить", callback_data=f'reject_{app["user_id"]}')
            ],
            [
                InlineKeyboardButton("👀 Посмотреть профиль", callback_data=f'view_{app["user_id"]}')
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = f"""
📨 Новая заявка:

👤 Имя: {app['full_name']}
🆔 ID: {app['user_id']}
📛 Username: @{app['username'] if app['username'] else 'нет'}
📅 Возраст: {app['age']}
💼 Опыт: {app['experience']}
⏰ Время работы: {app['work_time']}
        """
        await update.message.reply_text(text, reply_markup=reply_markup)
    
    log_admin_action(update.effective_user.id, "viewed_applications")

# Заявки на выплаты для админа
async def admin_payouts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT p.*, u.full_name, u.username 
        FROM payouts p 
        JOIN users u ON p.user_id = u.user_id 
        WHERE p.status = "pending"
    ''')
    payouts = cursor.fetchall()
    conn.close()
    
    if not payouts:
        await update.message.reply_text('✅ Нет заявок на выплаты')
        return
    
    for payout in payouts:
        keyboard = [
            [
                InlineKeyboardButton("✅ Подтвердить заявку", callback_data=f'payout_approve_{payout["id"]}'),
                InlineKeyboardButton("❌ Отклонить заявку", callback_data=f'payout_reject_{payout["id"]}')
            ],
            [
                InlineKeyboardButton("📎 Посмотреть доказательства", callback_data=f'payout_proof_{payout["id"]}')
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = f"""
💳 Заявка на выплату #{payout['id']}

👤 Работник: {payout['full_name']} (@{payout['username'] if payout['username'] else 'нет'})
🆔 ID: {payout['user_id']}
💵 Сумма: {payout['amount']:.2f} ₽
💸 Чистая сумма: {payout['net_amount']:.2f} ₽
👑 Доля владельца: {payout['owner_share']:.2f} ₽
📞 Телефон: {payout['phone']}
🏦 Банк: {payout['bank']}
👤 Владелец карты: {payout['card_owner']}
📝 Источник: {payout['source_text']}
📅 Дата: {payout['request_date'][:10]}
        """
        await update.message.reply_text(text, reply_markup=reply_markup)
    
    log_admin_action(update.effective_user.id, "viewed_payouts")

# Подтвержденные выплаты для админа
async def admin_approved_payouts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT p.*, u.full_name, u.username 
        FROM payouts p 
        JOIN users u ON p.user_id = u.user_id 
        WHERE p.status = "approved"
    ''')
    payouts = cursor.fetchall()
    conn.close()
    
    if not payouts:
        await update.message.reply_text('✅ Нет подтвержденных заявок на выплаты')
        return
    
    for payout in payouts:
        keyboard = [
            [
                InlineKeyboardButton("✅ Оплачено", callback_data=f'payout_complete_{payout["id"]}'),
                InlineKeyboardButton("❌ Удалить заявку", callback_data=f'payout_delete_{payout["id"]}')
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        text = f"""
✅ Подтвержденная заявка #{payout['id']}

👤 Работник: {payout['full_name']} (@{payout['username'] if payout['username'] else 'нет'})
🆔 ID: {payout['user_id']}
💵 Сумма: {payout['amount']:.2f} ₽
💸 Чистая сумма: {payout['net_amount']:.2f} ₽
👑 Доля владельца: {payout['owner_share']:.2f} ₽
📞 Телефон: {payout['phone']}
🏦 Банк: {payout['bank']}
👤 Владелец карты: {payout['card_owner']}
📅 Дата подтверждения: {payout['approved_date'][:10]}
        """
        await update.message.reply_text(text, reply_markup=reply_markup)
    
    log_admin_action(update.effective_user.id, "viewed_approved_payouts")

# Оплаченные выплаты для админа
async def admin_completed_payouts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT p.*, u.full_name, u.username 
        FROM payouts p 
        JOIN users u ON p.user_id = u.user_id 
        WHERE p.status = "completed"
        ORDER BY p.completed_date DESC
        LIMIT 20
    ''')
    payouts = cursor.fetchall()
    conn.close()
    
    if not payouts:
        await update.message.reply_text('✅ Нет оплаченных выплат')
        return
    
    text = "💰 Оплаченные выплаты:\n\n"
    for payout in payouts:
        text += f"💳 Выплата #{payout['id']}\n"
        text += f"👤 {payout['full_name']} (@{payout['username'] if payout['username'] else 'нет'})\n"
        text += f"💵 Сумма: {payout['amount']:.2f} ₽\n"
        text += f"💸 Чистая: {payout['net_amount']:.2f} ₽\n"
        text += f"👑 Доля владельца: {payout['owner_share']:.2f} ₽\n"
        text += f"📅 Дата оплаты: {payout['completed_date'][:10]}\n"
        text += "─" * 30 + "\n\n"
    
    if len(text) > 4000:
        parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for part in parts:
            await update.message.reply_text(part)
    else:
        await update.message.reply_text(text)
    
    log_admin_action(update.effective_user.id, "viewed_completed_payouts")

# Выгнать из команды
async def admin_fire_user(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('SELECT user_id, username, full_name FROM users WHERE status = "accepted"')
    users = cursor.fetchall()
    conn.close()
    
    if not users:
        await update.message.reply_text('✅ Нет принятых пользователей.')
        return
    
    text = "👥 Список принятых пользователей:\n\n"
    for user in users:
        text += f"👤 {user['full_name']} (@{user['username']})\n🆔 ID: {user['user_id']}\n\n"
    
    await update.message.reply_text(text)
    await update.message.reply_text("Введите ID пользователя, которого хотите выгнать:")
    
    context.user_data['waiting_for_fire_user'] = True

# Уведомления для админа
async def admin_notifications(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT * FROM notifications 
        WHERE admin_id = ? 
        ORDER BY created_at DESC 
        LIMIT 20
    ''', (ADMIN_ID,))
    notifications = cursor.fetchall()
    conn.close()
    
    if not notifications:
        await update.message.reply_text('✅ Нет уведомлений')
        return
    
    for notif in notifications:
        read_status = "✅" if notif['is_read'] else "🔔"
        keyboard = []
        if not notif['is_read']:
            keyboard.append([InlineKeyboardButton("✅ Прочитано", callback_data=f'read_{notif["id"]}')])
        
        reply_markup = InlineKeyboardMarkup(keyboard) if keyboard else None
        
        text = f"{read_status} {notif['created_at'][:16]}\n{notif['message']}"
        
        if reply_markup:
            await update.message.reply_text(text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text)

# Логи действий для админа
async def admin_logs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute('''
        SELECT al.*, u.username 
        FROM admin_logs al 
        LEFT JOIN users u ON al.target_user_id = u.user_id 
        ORDER BY al.created_at DESC 
        LIMIT 20
    ''')
    logs = cursor.fetchall()
    conn.close()
    
    if not logs:
        await update.message.reply_text('📝 Логов действий не найдено')
        return
    
    text = "📝 Последние действия:\n\n"
    for log in logs:
        target_info = f"@{log['username']}" if log['username'] else log['target_user_id']
        text += f"🕒 {log['created_at'][:16]}\n"
        text += f"👤 Admin: {log['admin_id']}\n"
        text += f"📝 Действие: {log['action']}\n"
        text += f"🎯 Цель: {target_info}\n"
        if log['details']:
            text += f"📋 Детали: {log['details']}\n"
        text += "─" * 20 + "\n"
    
    if len(text) > 4000:
        parts = [text[i:i+4000] for i in range(0, len(text), 4000)]
        for part in parts:
            await update.message.reply_text(part)
    else:
        await update.message.reply_text(text)
    
    log_admin_action(update.effective_user.id, "viewed_logs")

# Обработчики callback кнопок
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    data = query.data.split('_')
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        if data[0] == 'accept':
            user_id = int(data[1])
            cursor.execute('''
                UPDATE users 
                SET status = "accepted", join_date = ? 
                WHERE user_id = ?
            ''', (datetime.now().isoformat(), user_id))
            conn.commit()
            
            # Получаем данные пользователя
            cursor.execute('SELECT full_name FROM users WHERE user_id = ?', (user_id,))
            user = cursor.fetchone()
            
            await query.edit_message_text(f'✅ Пользователь {user["full_name"]} принят в команду!')
            
            # Уведомляем пользователя и отправляем новое меню
            try:
                await send_user_menu_to_user(context, user_id)
            except Exception as e:
                logger.error(f"Failed to notify user: {e}")
            
            log_admin_action(
                query.from_user.id, 
                "accepted_application", 
                user_id, 
                f"User {user['full_name']} accepted to team"
            )
            
        elif data[0] == 'reject':
            user_id = int(data[1])
            cursor.execute('SELECT full_name FROM users WHERE user_id = ?', (user_id,))
            user = cursor.fetchone()
            cursor.execute('DELETE FROM users WHERE user_id = ?', (user_id,))
            conn.commit()
            
            await query.edit_message_text(f'❌ Заявка от {user["full_name"]} отклонена')
            
            # Уведомляем пользователя
            try:
                await context.bot.send_message(user_id, '❌ К сожалению, ваша заявка была отклонена.')
            except Exception as e:
                logger.error(f"Failed to notify user: {e}")
            
            log_admin_action(
                query.from_user.id, 
                "rejected_application", 
                user_id, 
                f"User {user['full_name']} application rejected"
            )
            
        elif data[0] == 'view':
            user_id = int(data[1])
            cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
            user = cursor.fetchone()
            
            if user:
                text = f"""
👤 Профиль пользователя:

🆔 ID: {user['user_id']}
📛 Username: @{user['username'] if user['username'] else 'нет'}
👤 Имя: {user['full_name']}
📅 Возраст: {user['age']}
💼 Опыт: {user['experience']}
⏰ Время работы: {user['work_time']}
📊 Статус: {user['status']}
📈 Работ: {user['total_works']}
💰 Заработано: {user['total_earned']:.2f} ₽
                """
                await query.message.reply_text(text)
            else:
                await query.answer('Пользователь не найден')
                
        elif data[0] == 'payout':
            if data[1] == 'approve':
                payout_id = int(data[2])
                cursor.execute('''
                    UPDATE payouts 
                    SET status = "approved", approved_date = ?, admin_id = ?
                    WHERE id = ?
                ''', (datetime.now().isoformat(), query.from_user.id, payout_id))
                conn.commit()
                
                await query.edit_message_text(f'✅ Заявка на выплату #{payout_id} подтверждена! Теперь нужно выполнить перевод.')
                
                log_admin_action(
                    query.from_user.id, 
                    "approved_payout", 
                    payout_id, 
                    f"Payout #{payout_id} approved"
                )
                
            elif data[1] == 'reject':
                payout_id = int(data[2])
                cursor.execute('SELECT * FROM payouts WHERE id = ?', (payout_id,))
                payout = cursor.fetchone()
                
                cursor.execute('''
                    UPDATE payouts 
                    SET status = "rejected", approved_date = ?, admin_id = ?
                    WHERE id = ?
                ''', (datetime.now().isoformat(), query.from_user.id, payout_id))
                conn.commit()
                
                await query.edit_message_text(f'❌ Заявка на выплату #{payout_id} отклонена')
                
                # Уведомляем пользователя
                try:
                    await context.bot.send_message(
                        payout['user_id'], 
                        f'❌ Ваша заявка на выплату #{payout_id} отклонена. Свяжитесь с администратором для уточнений.'
                    )
                except Exception as e:
                    logger.error(f"Failed to notify user about payout rejection: {e}")
                
                log_admin_action(
                    query.from_user.id, 
                    "rejected_payout", 
                    payout_id, 
                    f"Payout #{payout_id} rejected"
                )
                
            elif data[1] == 'complete':
                payout_id = int(data[2])
                cursor.execute('SELECT * FROM payouts WHERE id = ?', (payout_id,))
                payout = cursor.fetchone()
                
                cursor.execute('''
                    UPDATE payouts 
                    SET status = "completed", completed_date = ?, admin_id = ?
                    WHERE id = ?
                ''', (datetime.now().isoformat(), query.from_user.id, payout_id))
                
                # Обновляем статистику пользователя
                cursor.execute('''
                    UPDATE users 
                    SET total_payouts = total_payouts + 1, 
                        total_earned = total_earned + ?
                    WHERE user_id = ?
                ''', (payout['net_amount'], payout['user_id']))
                conn.commit()
                
                await query.edit_message_text(f'✅ Выплата #{payout_id} завершена!')
                
                # Уведомляем пользователя
                try:
                    await context.bot.send_message(
                        payout['user_id'], 
                        f'💵 Ваша выплата на {payout["net_amount"]:.2f} ₽ завершена! Деньги переведены.'
                    )
                except Exception as e:
                    logger.error(f"Failed to notify user about payout completion: {e}")
                
                log_admin_action(
                    query.from_user.id, 
                    "completed_payout", 
                    payout_id, 
                    f"Payout #{payout_id} completed"
                )
                
            elif data[1] == 'delete':
                payout_id = int(data[2])
                cursor.execute('SELECT * FROM payouts WHERE id = ?', (payout_id,))
                payout = cursor.fetchone()
                
                cursor.execute('DELETE FROM payouts WHERE id = ?', (payout_id,))
                conn.commit()
                
                await query.edit_message_text(f'🗑️ Заявка на выплату #{payout_id} удалена')
                
                # Уведомляем пользователя
                try:
                    await context.bot.send_message(
                        payout['user_id'], 
                        f'❌ Ваша заявка на выплату #{payout_id} была удалена администратором.'
                    )
                except Exception as e:
                    logger.error(f"Failed to notify user about payout deletion: {e}")
                
                log_admin_action(
                    query.from_user.id, 
                    "deleted_payout", 
                    payout_id, 
                    f"Payout #{payout_id} deleted"
                )
                
            elif data[1] == 'proof':
                payout_id = int(data[2])
                cursor.execute('SELECT source_text, phone, bank, card_owner, bad_intent_file_id, transfer_file_id FROM payouts WHERE id = ?', (payout_id,))
                payout = cursor.fetchone()
                
                # Отправляем информацию о заявке
                info_text = f"""
📋 Информация по заявке #{payout_id}:

📝 Источник: {payout['source_text']}
📞 Телефон: {payout['phone']}
🏦 Банк: {payout['bank']}
👤 Владелец карты: {payout['card_owner']}
                """
                await context.bot.send_message(
                    chat_id=query.message.chat_id,
                    text=info_text
                )
                
                # Отправляем скриншоты
                if payout['bad_intent_file_id']:
                    try:
                        await context.bot.send_photo(
                            chat_id=query.message.chat_id,
                            photo=payout['bad_intent_file_id'],
                            caption=f'📸 Скриншот плохих намерений для выплаты #{payout_id}'
                        )
                    except Exception as e:
                        await query.answer('❌ Не удалось загрузить скриншот плохих намерений')
                        logger.error(f"Failed to send bad intent screenshot: {e}")
                
                if payout['transfer_file_id']:
                    try:
                        await context.bot.send_photo(
                            chat_id=query.message.chat_id,
                            photo=payout['transfer_file_id'],
                            caption=f'📸 Скриншот перевода для выплаты #{payout_id}'
                        )
                    except Exception as e:
                        await query.answer('❌ Не удалось загрузить скриншот перевода')
                        logger.error(f"Failed to send transfer screenshot: {e}")
        
        elif data[0] == 'read':
            notification_id = int(data[1])
            cursor.execute('UPDATE notifications SET is_read = 1 WHERE id = ?', (notification_id,))
            conn.commit()
            
            # Редактируем сообщение с уведомлением
            original_text = query.message.text
            if not original_text.startswith('✅'):
                await query.edit_message_text(f'✅ {original_text}')
            await query.answer('Уведомление помечено как прочитанное')
            
            log_admin_action(
                query.from_user.id, 
                "read_notification", 
                None, 
                f"Notification #{notification_id} marked as read"
            )
        
        conn.commit()
        
    except Exception as e:
        logger.error(f"Error in button handler: {e}")
        await query.answer('❌ Произошла ошибка')
    finally:
        conn.close()

# Обработка текстовых сообщений для админа
async def admin_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        return
    
    text = update.message.text
    
    if text == '📊 Статистика':
        await admin_stats(update, context)
    elif text == '👥 Список работников':
        await admin_workers_list(update, context)
    elif text == '📨 Заявки на вступление':
        await admin_applications(update, context)
    elif text == '💳 Заявки на выплаты':
        await admin_payouts(update, context)
    elif text == '✅ Подтвержденные выплаты':
        await admin_approved_payouts(update, context)
    elif text == '💰 Оплаченные выплаты':
        await admin_completed_payouts(update, context)
    elif text == '🚫 Выгнать из команды':
        await admin_fire_user(update, context)
    elif text == '📋 Уведомления':
        await admin_notifications(update, context)
    elif text == '📝 Логи действий':
        await admin_logs(update, context)
    elif context.user_data.get('waiting_for_fire_user'):
        try:
            user_id = int(text)
            user = get_user_data(user_id)
            
            if user and user['status'] == 'accepted':
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute('UPDATE users SET status = "fired" WHERE user_id = ?', (user_id,))
                conn.commit()
                conn.close()
                
                await update.message.reply_text(f'✅ Пользователь {user["full_name"]} был выгнан из команды.')
                
                # Уведомляем пользователя
                try:
                    await context.bot.send_message(
                        user_id, 
                        '❌ Вы были исключены из команды администратором.'
                    )
                except Exception as e:
                    logger.error(f"Failed to notify user about removal: {e}")
                
                log_admin_action(
                    update.effective_user.id, 
                    "fired_user", 
                    user_id, 
                    f"User {user['full_name']} fired from team"
                )
            else:
                await update.message.reply_text('❌ Пользователь с таким ID не найден или не является участником команды.')
            
            context.user_data['waiting_for_fire_user'] = False
            
        except ValueError:
            await update.message.reply_text('❌ Введите корректный ID пользователя (число).')

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    user_status = get_user_status(user_id)
    
    if user_status == 'accepted':
        await show_user_menu(update, context)
    elif user_status == 'pending':
        await show_pending_menu(update, context)
    else:
        await show_new_user_menu(update, context)
    
    return ConversationHandler.END

def main() -> None:
    # Инициализация базы данных
    init_db()
    
    # Создание Application
    application = Application.builder().token(BOT_TOKEN).build()

    # Обработчик заявки
    application_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex('^(📋 Подать заявку)$'), application_start)],
        states={
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, application_name)],
            AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, application_age)],
            EXPERIENCE: [MessageHandler(filters.TEXT & ~filters.COMMAND, application_experience)],
            WORK_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, application_work_time)],
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    # Обработчик выплат
    payout_conv = ConversationHandler(
        entry_points=[MessageHandler(filters.Regex('^(💵 Заявка на выплату)$'), payout_start)],
        states={
            PAYOUT_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, payout_amount)],
            PAYOUT_SOURCE: [MessageHandler(filters.TEXT & ~filters.COMMAND, payout_source)],
            PAYOUT_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, payout_phone)],
            PAYOUT_BANK: [MessageHandler(filters.TEXT & ~filters.COMMAND, payout_bank)],
            PAYOUT_CARD_OWNER: [MessageHandler(filters.TEXT & ~filters.COMMAND, payout_card_owner)],
            PAYOUT_BAD_INTENT: [MessageHandler(filters.PHOTO, payout_bad_intent)],
            PAYOUT_TRANSFER: [MessageHandler(filters.PHOTO, payout_transfer)],
        },
        fallbacks=[CommandHandler('cancel', cancel)]
    )

    # Добавление обработчиков
    application.add_handler(application_conv)
    application.add_handler(payout_conv)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", show_admin_panel))
    application.add_handler(MessageHandler(filters.Regex('^(👤 Мой профиль)$'), profile))
    application.add_handler(MessageHandler(filters.Regex('^(📦 Мануал)$'), show_manual))
    application.add_handler(MessageHandler(filters.TEXT & filters.ChatType.PRIVATE, admin_message_handler))
    application.add_handler(CallbackQueryHandler(button_handler))

    # Запуск бота
    logger.info("Бот запущен!")
    application.run_polling()

if __name__ == '__main__':
    main()
