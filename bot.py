import asyncio, csv, os, logging
from datetime import datetime
import aiosqlite
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ChatMemberStatus, ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile
from aiogram.client.default import DefaultBotProperties

load_dotenv()
TOKEN=os.getenv('BOT_TOKEN','').strip(); BOT_USERNAME=os.getenv('BOT_USERNAME','').strip().lstrip('@')
ADMIN_IDS={int(x) for x in os.getenv('ADMIN_IDS','').replace(' ','').split(',') if x.isdigit()}
CHANNEL_USERNAME=os.getenv('CHANNEL_USERNAME','@AskOGE'); CHANNEL_URL=os.getenv('CHANNEL_URL','https://t.me/AskOGE')
MANAGER_USERNAME=os.getenv('MANAGER_USERNAME','@leraahu'); NEED=int(os.getenv('REFERRALS_REQUIRED','10')); PRICE=os.getenv('PAID_ACCESS_PRICE','399')
DB=os.getenv('DATABASE_PATH','bot.db')
if not TOKEN or not BOT_USERNAME: raise RuntimeError('Fill BOT_TOKEN and BOT_USERNAME in .env')
logging.basicConfig(level=logging.INFO); r=Router()
class UserStates(StatesGroup): waiting_region=State()
class AdminStates(StatesGroup): waiting_broadcast=State()

def kb_sub(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='📢 Подписаться на канал',url=CHANNEL_URL)],[InlineKeyboardButton(text='✅ Готово',callback_data='check_sub')]])
def kb_main(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='⭐️ Профиль',callback_data='profile')],[InlineKeyboardButton(text='💳 Не хочу приглашать',callback_data='paid')]])
def kb_back(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='⬅️ Назад',callback_data='main')]])
def kb_mgr(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='💬 Написать менеджеру',url='https://t.me/'+MANAGER_USERNAME.lstrip('@'))]])
def kb_admin(): return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='📣 Рассылка',callback_data='adm_broadcast')],[InlineKeyboardButton(text='👥 Кол-во пользователей',callback_data='adm_stats')],[InlineKeyboardButton(text='📁 Экспорт CSV',callback_data='adm_export')]])
def reflink(uid): return f'https://t.me/{BOT_USERNAME}?start={uid}'

async def init_db():
 async with aiosqlite.connect(DB) as db:
  await db.execute('CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY, username TEXT, first_name TEXT, region TEXT, referrer_id INTEGER, subscribed INTEGER DEFAULT 0, referral_count INTEGER DEFAULT 0, reward_sent INTEGER DEFAULT 0, created_at TEXT)'); await db.commit()
async def user(uid):
 async with aiosqlite.connect(DB) as db:
  db.row_factory=aiosqlite.Row; rows=await db.execute_fetchall('SELECT * FROM users WHERE user_id=?',(uid,)); return dict(rows[0]) if rows else None
async def add_user(m, ref=None):
 if ref==m.from_user.id: ref=None
 async with aiosqlite.connect(DB) as db:
  ex=await db.execute_fetchall('SELECT user_id FROM users WHERE user_id=?',(m.from_user.id,))
  if ex: await db.execute('UPDATE users SET username=?, first_name=? WHERE user_id=?',(m.from_user.username,m.from_user.first_name,m.from_user.id))
  else: await db.execute('INSERT INTO users(user_id,username,first_name,referrer_id,created_at) VALUES(?,?,?,?,?)',(m.from_user.id,m.from_user.username,m.from_user.first_name,ref,datetime.utcnow().isoformat()))
  await db.commit()
async def subscribed(bot, uid):
 try:
  cm=await bot.get_chat_member(CHANNEL_USERNAME, uid); return cm.status in {ChatMemberStatus.MEMBER,ChatMemberStatus.ADMINISTRATOR,ChatMemberStatus.CREATOR}
 except Exception: return False
async def reward(bot, uid):
 async with aiosqlite.connect(DB) as db: await db.execute('UPDATE users SET reward_sent=1 WHERE user_id=?',(uid,)); await db.commit()
 await bot.send_message(uid, f'🏆 <b>Поздравляем!</b>\n\nВы пригласили {NEED} пользователей. Для получения учебных материалов напишите менеджеру: {MANAGER_USERNAME}', reply_markup=kb_mgr())
async def main_menu(target):
 u=await user(target.from_user.id); c=u.get('referral_count',0) if u else 0
 text=f'👥 <b>Приглашено пользователей:</b> {c}/{NEED}\n\n🔗 <b>Ваша пригласительная ссылка:</b>\n{reflink(target.from_user.id)}\n\n❗️ Для получения доступа необходимо пригласить не менее {NEED} людей ❗️'
 if isinstance(target, CallbackQuery): await target.message.edit_text(text, reply_markup=kb_main())
 else: await target.answer(text, reply_markup=kb_main())

@r.message(Command('start'))
async def start(m:Message, command:CommandObject, state:FSMContext):
 await state.clear(); ref=int(command.args) if command.args and command.args.isdigit() else None; await add_user(m,ref); u=await user(m.from_user.id)
 if not u['subscribed']:
  await m.answer('‼️ <b>Для получения бесплатных материалов тебе нужно подписаться на все наши каналы</b> ‼️\n\n➡️ Обязательно подпишись на канал, без подписки бот не продолжит работу!', reply_markup=kb_sub())
 elif not u.get('region'):
  await state.set_state(UserStates.waiting_region); await m.answer('✅ <b>Вы успешно подписались на канал!</b>\n\nДля получения материалов напишите ваш регион.\n\nПример: <b>77</b>')
 else: await main_menu(m)
@r.callback_query(F.data=='check_sub')
async def check(c:CallbackQuery, state:FSMContext, bot:Bot):
 if not await subscribed(bot,c.from_user.id): await c.answer('Сначала подпишитесь на канал 👇',show_alert=True); return
 u=await user(c.from_user.id)
 if not u['subscribed'] and u.get('referrer_id'):
  async with aiosqlite.connect(DB) as db: await db.execute('UPDATE users SET referral_count=referral_count+1 WHERE user_id=?',(u['referrer_id'],)); await db.commit()
  ref=await user(u['referrer_id']); cnt=ref['referral_count']; await bot.send_message(u['referrer_id'],f'🎉 По вашей ссылке прошёл новый пользователь!\n👥 Приглашено: <b>{cnt}/{NEED}</b>')
  if cnt>=NEED and not ref['reward_sent']: await reward(bot,u['referrer_id'])
 async with aiosqlite.connect(DB) as db: await db.execute('UPDATE users SET subscribed=1 WHERE user_id=?',(c.from_user.id,)); await db.commit()
 await state.set_state(UserStates.waiting_region); await c.message.edit_text('✅ <b>Вы успешно подписались на канал!</b>\n\nДля получения материалов напишите ваш регион.\n\nПример: <b>77</b>')
@r.message(UserStates.waiting_region)
async def reg(m:Message, state:FSMContext):
 if not m.text or not m.text.strip().isdigit(): await m.answer('⚠️ Введите регион цифрами. Например: <b>77</b>'); return
 async with aiosqlite.connect(DB) as db: await db.execute('UPDATE users SET region=? WHERE user_id=?',(m.text.strip(),m.from_user.id)); await db.commit()
 await state.clear(); await main_menu(m)
@r.callback_query(F.data=='main')
async def cbmain(c): await main_menu(c); await c.answer()
@r.callback_query(F.data=='profile')
async def prof(c):
 u=await user(c.from_user.id); await c.message.edit_text(f'⭐️ <b>Ваш профиль</b>\n\n👤 <b>Имя:</b> {u.get("first_name") or "-"}\n🌍 <b>Регион:</b> {u.get("region") or "-"}\n\n🔗 <b>Реферальная ссылка:</b>\n{reflink(c.from_user.id)}\n\n👥 <b>Приглашено пользователей:</b> {u.get("referral_count",0)}/{NEED}', reply_markup=kb_back()); await c.answer()
@r.callback_query(F.data=='paid')
async def paid(c): await c.message.edit_text(f'💳 <b>Быстрый доступ</b>\n\nЕсли вы не хотите приглашать рефералов, можно получить доступ к учебным материалам сразу.\n\nСтоимость: <b>{PRICE} ₽</b>\nМенеджер: {MANAGER_USERNAME}', reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='🛒 Купить доступ',url='https://t.me/'+MANAGER_USERNAME.lstrip('@'))],[InlineKeyboardButton(text='⬅️ Назад',callback_data='main')]])); await c.answer()
@r.message(Command('admin'))
async def admin(m,state:FSMContext):
 await state.clear(); await m.answer('🛠 <b>Админ-панель</b>' if m.from_user.id in ADMIN_IDS else '⛔️ Нет доступа.', reply_markup=kb_admin() if m.from_user.id in ADMIN_IDS else None)
@r.callback_query(F.data=='adm_stats')
async def stats(c):
 async with aiosqlite.connect(DB) as db: row=(await db.execute_fetchall('SELECT COUNT(*), SUM(subscribed), SUM(CASE WHEN region IS NOT NULL THEN 1 ELSE 0 END) FROM users'))[0]
 await c.message.edit_text(f'📊 <b>Статистика</b>\n\n👥 Всего: <b>{row[0] or 0}</b>\n✅ Подписались: <b>{row[1] or 0}</b>\n🌍 Указали регион: <b>{row[2] or 0}</b>', reply_markup=kb_admin())
@r.callback_query(F.data=='adm_broadcast')
async def br(c,state:FSMContext): await state.set_state(AdminStates.waiting_broadcast); await c.message.edit_text('📣 Отправьте текст рассылки.')
@r.message(AdminStates.waiting_broadcast)
async def br2(m,state:FSMContext,bot:Bot):
 await state.clear(); rows=[]
 async with aiosqlite.connect(DB) as db: rows=await db.execute_fetchall('SELECT user_id FROM users')
 ok=bad=0
 for (uid,) in rows:
  try: await bot.send_message(uid,m.html_text); ok+=1; await asyncio.sleep(.04)
  except Exception: bad+=1
 await m.answer(f'✅ Рассылка завершена. Отправлено: {ok}, ошибок: {bad}', reply_markup=kb_admin())
@r.callback_query(F.data=='adm_export')
async def export(c,bot:Bot):
 async with aiosqlite.connect(DB) as db: rows=await db.execute_fetchall('SELECT * FROM users')
 with open('users_export.csv','w',newline='',encoding='utf-8') as f: csv.writer(f).writerows(rows)
 await bot.send_document(c.from_user.id, FSInputFile('users_export.csv'), caption='📁 Экспорт пользователей')
async def main():
 await init_db(); bot=Bot(TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML)); dp=Dispatcher(storage=MemoryStorage()); dp.include_router(r); await dp.start_polling(bot)
if __name__=='__main__': asyncio.run(main())
