import telebot
from telebot import types
import sqlite3
import os
import uuid
import logging
import re

# === LOGLAMA ===
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# === YENİ TOKEN (BURAYA BOTFATHER-DAN ALINAN YENİ TOKENİ YAZIN) ===
TOKEN = '8057790528:AAFpw9A_Y3arCGGO6XmHqgn5uBRJedadVP0'  # <-- BURANI DƏYİŞDİRİN

bot = telebot.TeleBot(TOKEN, parse_mode='Markdown')

# === KONFiQURASiYA ===
ADMIN_ID = None  # İlk mesajda avto-təyin olunacaq
DB_NAME = "shop.db"
PHOTO_DIR = "photos"
os.makedirs(PHOTO_DIR, exist_ok=True)
MAX_PHOTO_SIZE = 5 * 1024 * 1024  # 5MB

# === TƏHLÜKƏSİZ DB ===
def safe_execute(query, params=()):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    try:
        c.execute(query, params)
        conn.commit()
    except sqlite3.Error as e:
        logger.error(f"DB xətası: {e}")
        conn.rollback()
    finally:
        conn.close()

def init_db():
    safe_execute('''CREATE TABLE IF NOT EXISTS categories (
                 id INTEGER PRIMARY KEY,
                 name TEXT UNIQUE)''')
    safe_execute('''CREATE TABLE IF NOT EXISTS products (
                 id INTEGER PRIMARY KEY,
                 category TEXT,
                 name TEXT,
                 price TEXT,
                 photo TEXT,
                 FOREIGN KEY(category) REFERENCES categories(name))''')
    
    default_cats = ['Qəlyan', 'Vape', 'Snus', 'Terea', 'Yağlar']
    for cat in default_cats:
        safe_execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (cat,))

init_db()

# === SANITIZE INPUT ===
def sanitize(text):
    return re.sub(r'[^a-zA-Z0-9əıöğüçşƏIÖĞÜÇŞ\s\.\-]', '', str(text).strip())

# === STATE ===
admin_state = {}
user_order = {}

# === ADMIN ID AVTO-TƏYİN ===
@bot.message_handler(func=lambda m: True)
def catch_first_message(message):
    global ADMIN_ID
    if ADMIN_ID is None:
        ADMIN_ID = message.from_user.id
        logger.info(f"Admin ID: {ADMIN_ID}")
        bot.send_message(ADMIN_ID, "*Bot işə düşdü!*\n`/admin` yazın.", parse_mode='Markdown')

# === ADMIN PANELİ ===
@bot.message_handler(commands=['admin'])
def admin_panel(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "İcazə yoxdur!")
        return
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("Kateqoriya", callback_data='admin_cat'),
        types.InlineKeyboardButton("Məhsul", callback_data='admin_prod')
    )
    bot.send_message(message.chat.id, "*ADMIN PANELİ*", reply_markup=markup)

# === KATEQORİYA ===
@bot.callback_query_handler(func=lambda call: call.data == 'admin_cat')
def admin_category(call):
    if call.from_user.id != ADMIN_ID: return
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT name FROM categories")
    cats = [row[0] for row in c.fetchall()]
    conn.close()
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    for cat in cats:
        markup.add(types.InlineKeyboardButton(cat, callback_data=f'cat_edit_{cat}'))
    markup.add(types.InlineKeyboardButton("Yeni", callback_data='cat_add'))
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.id,
                          text="*Kateqoriyalar:*", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'cat_add')
def cat_add_start(call):
    admin_state[call.from_user.id] = {'action': 'cat_add'}
    bot.send_message(call.message.chat.id, "Kateqoriya adını yazın:")

# === MƏHSUL ƏLAVƏ ===
@bot.callback_query_handler(func=lambda call: call.data == 'admin_prod')
def admin_products(call):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT name FROM categories")
    cats = [row[0] for row in c.fetchall()]
    conn.close()
    
    markup = types.InlineKeyboardMarkup(row_width=1)
    for cat in cats:
        markup.add(types.InlineKeyboardButton(cat, callback_data=f'prod_view_{cat}'))
    markup.add(types.InlineKeyboardButton("Yeni", callback_data='prod_add'))
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.id,
                          text="*Məhsullar:*", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('prod_view_'))
def view_products(call):
    cat = call.data.split('_', 2)[2]
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT id, name, price FROM products WHERE category=?", (cat,))
    prods = c.fetchall()
    conn.close()
    
    markup = types.InlineKeyboardMarkup()
    for pid, name, price in prods:
        markup.add(types.InlineKeyboardButton(f"{name} – {price}", callback_data=f'prod_edit_{pid}'))
    markup.add(types.InlineKeyboardButton("Geri", callback_data='admin_prod'))
    bot.edit_message_text(chat_id=call.message.chat.id, message_id=call.message.id,
                          text=f"*{cat}*:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'prod_add')
def prod_add_start(call):
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT name FROM categories")
    cats = [row[0] for row in c.fetchall()]
    conn.close()
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    for cat in cats:
        markup.add(types.InlineKeyboardButton(cat, callback_data=f'prod_cat_{cat}'))
    bot.send_message(call.message.chat.id, "Kateqoriya seçin:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('prod_cat_'))
def prod_add_cat(call):
    cat = call.data.split('_', 2)[2]
    admin_state[call.from_user.id] = {'action': 'prod_add', 'cat': cat, 'step': 1}
    bot.send_message(call.message.chat.id, "Məhsul adını yazın:")

# === SİFARİŞ ===
@bot.callback_query_handler(func=lambda call: call.data.startswith('order_'))
def start_order(call):
    product = sanitize(call.data.split('_', 1)[1])
    user_id = call.from_user.id
    user_order[user_id] = {'product': product, 'step': 1}
    bot.send_message(call.message.chat.id, "Ad və soyad:", reply_markup=types.ForceReply())

@bot.message_handler(func=lambda m: m.from_user.id in user_order)
def handle_order(message):
    user_id = message.from_user.id
    data = user_order[user_id]
    step = data['step']
    
    try:
        if step == 1:
            data['name'] = sanitize(message.text)
            data['step'] = 2
            bot.send_message(user_id, "Telefon (+994 ilə):", reply_markup=types.ForceReply())
        elif step == 2:
            phone = re.sub(r'[^0-9+]', '', message.text)
            if not phone.startswith('+994'):
                raise ValueError("+994 ilə başlamalıdır!")
            data['phone'] = phone
            data['step'] = 3
            bot.send_message(user_id, "Ünvan:", reply_markup=types.ForceReply())
        elif step == 3:
            data['address'] = sanitize(message.text)
            
            order_text = f"SİFARİŞ\n{data['product']}\n{data['name']}\n{data['phone']}\n{data['address']}"
            wa_url = f"https://wa.me/994777343454?text={order_text.replace(' ', '%20')}"
            
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("WhatsApp-a yaz", url=wa_url))
            bot.send_message(user_id, "*Sifariş qəbul edildi!*", reply_markup=markup)
            bot.send_message(ADMIN_ID, order_text)
            del user_order[user_id]
    except Exception as e:
        bot.send_message(user_id, f"Xəta: {str(e)}")

# === MƏHSUL GÖSTƏRİLMƏSİ ===
@bot.callback_query_handler(func=lambda call: call.data.startswith('cat_'))
def show_category(call):
    cat = call.data.split('_', 1)[1]
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT name, price, photo FROM products WHERE category=?", (cat,))
    prods = c.fetchall()
    conn.close()
    
    for name, price, photo in prods:
        caption = f"*{name}*\n{price}"
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("Sifariş ver", callback_data=f'order_{name}'))
        
        if photo and os.path.exists(os.path.join(PHOTO_DIR, photo)):
            with open(os.path.join(PHOTO_DIR, photo), 'rb') as f:
                bot.send_photo(call.message.chat.id, f, caption=caption, reply_markup=markup)
        else:
            bot.send_message(call.message.chat.id, caption, reply_markup=markup)

# === ƏSAS MENYU ===
@bot.message_handler(commands=['start'])
def start(message):
    markup = types.InlineKeyboardMarkup(row_width=2)
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT name FROM categories")
    for row in c.fetchall():
        markup.add(types.InlineKeyboardButton(row[0], callback_data=f'cat_{row[0]}'))
    conn.close()
    markup.add(types.InlineKeyboardButton("Haqqımızda", callback_data='about'))
    bot.send_message(message.chat.id, "*Fruity Shop-a xoş gəldiniz!*", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data == 'about')
def about(call):
    bot.send_message(call.message.chat.id, 
        "*FRUITY SHOP*\n"
        "28 May, Xəqani 86G, Bakı\n"
        "+994 77 734 34 54", parse_mode='Markdown')

# === FOTO QƏBULU ===
@bot.message_handler(content_types=['photo'], func=lambda m: m.from_user.id == ADMIN_ID and m.from_user.id in admin_state)
def handle_photo(message):
    state = admin_state[message.from_user.id]
    if state.get('action') != 'prod_add' or state.get('step') != 3:
        return
    
    try:
        file_info = bot.get_file(message.photo[-1].file_id)
        if file_info.file_size > MAX_PHOTO_SIZE:
            raise ValueError("Şəkil çox böyükdür!")
        
        downloaded = bot.download_file(file_info.file_path)
        photo_name = f"{uuid.uuid4().hex}.jpg"
        photo_path = os.path.join(PHOTO_DIR, photo_name)
        with open(photo_path, 'wb') as f:
            f.write(downloaded)
        
        safe_execute("INSERT INTO products (category, name, price, photo) VALUES (?, ?, ?, ?)",
                    (state['cat'], state['name'], state['price'], photo_name))
        bot.send_message(message.chat.id, f"Əlavə edildi!\n{state['name']} – {state['price']}")
        del admin_state[message.from_user.id]
    except Exception as e:
        bot.send_message(message.chat.id, f"Xəta: {str(e)}")

# === ADMIN INPUT ===
@bot.message_handler(func=lambda m: m.from_user.id == ADMIN_ID and m.from_user.id in admin_state)
def handle_admin_input(message):
    user_id = message.from_user.id
    state = admin_state[user_id]
    action = state['action']
    
    try:
        if action == 'cat_add':
            name = sanitize(message.text)
            if not name:
                raise ValueError("Ad boş ola bilməz!")
            safe_execute("INSERT INTO categories (name) VALUES (?)", (name,))
            bot.send_message(user_id, f"Əlavə edildi: {name}")
            del admin_state[user_id]
        
        elif action == 'prod_add':
            step = state['step']
            if step == 1:
                state['name'] = sanitize(message.text)
                state['step'] = 2
                bot.send_message(user_id, "Qiymət:")
            elif step == 2:
                state['price'] = message.text
                state['step'] = 3
                bot.send_message(user_id, "Şəkil göndərin:")
    except Exception as e:
        bot.send_message(user_id, f"Xəta: {str(e)}")

# === BAŞLAT ===
print("BOT İŞƏ DÜŞDÜ – TƏMİZ VƏ TƏHLÜKƏSİZ!")
bot.infinity_polling()