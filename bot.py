import asyncio
import logging
import re
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, CallbackQuery, FSInputFile, InlineKeyboardButton
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import BOT_TOKEN, OWNER_ID, WELCOME_PHOTO
from database import (
    init_db, ensure_user, is_blocked, is_admin, is_owner, get_user,
    get_price, set_price, update_balance, set_balance, add_earned,
    get_all_users, get_admins, set_admin, block_user,
    add_to_queue, get_queue, get_queue_count, get_queue_item,
    update_queue_status, get_active_by_admin,
    create_withdrawal, get_pending_withdrawals, update_withdrawal, get_withdrawal
)
from keyboards import (
    main_menu, admin_panel, take_cancel_kb, request_code_kb,
    accept_reject_kb, balance_kb, withdraw_action_kb, confirm_reset_kb, back_to_panel
)
from states import UserStates, AdminStates

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher()


def phone_valid(phone: str) -> bool:
    # Format +7XXXXXXXXXX
    return bool(re.fullmatch(r"\+7\d{10}", phone.strip()))


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = await ensure_user(message.from_user.id, message.from_user.username)
    if await is_blocked(message.from_user.id):
        await message.answer("Вы заблокированы в боте.")
        return

    username = message.from_user.username or str(message.from_user.id)
    text = (
        f"<b>Здравствуйте @{username}!</b>\n"
        f"<blockquote>(Liberty Squad) - Сервис для приёма/выдачи смс от мессенджера MAX\n\n"
        f"Принимаем ваши номера с 8:00 до 22:00\n\n"
        f"Стабильные выплаты 24/7\n\n"
        f"Выплачиваем на ваш USDT Кошелёк</blockquote>\n"
        f"<b>Выберите нужную функцию ниже.</b>"
    )
    try:
        photo = FSInputFile(WELCOME_PHOTO)
        await message.answer_photo(photo=photo, caption=text, reply_markup=main_menu())
    except Exception as e:
        logger.error(f"Photo error: {e}")
        await message.answer(text, reply_markup=main_menu())


@dp.message(Command("panel"))
async def cmd_panel(message: Message, state: FSMContext):
    await state.clear()
    if not await is_admin(message.from_user.id):
        await message.answer("Доступ запрещён.")
        return
    if await is_blocked(message.from_user.id):
        await message.answer("Вы заблокированы.")
        return
    await message.answer("Панель администратора", reply_markup=admin_panel())


@dp.callback_query(F.data == "admin_panel")
async def cb_admin_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    if not await is_admin(callback.from_user.id):
        await callback.answer("Доступ запрещён.", show_alert=True)
        return
    await callback.message.edit_text("Панель администратора", reply_markup=admin_panel())
    await callback.answer()


# ========== USER: SUBMIT MAX ==========
@dp.callback_query(F.data == "submit_max")
async def cb_submit_max(callback: CallbackQuery, state: FSMContext):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    await state.set_state(UserStates.waiting_phone)
    await callback.message.answer("Отправьте номер в формате: +79999999999")
    await callback.answer()


@dp.message(UserStates.waiting_phone)
async def process_phone(message: Message, state: FSMContext):
    if await is_blocked(message.from_user.id):
        await state.clear()
        return
    phone = message.text.strip()
    if not phone_valid(phone):
        await message.answer("Неверный формат. Отправьте номер в формате: +79999999999")
        return

    queue_id = await add_to_queue(message.from_user.id, phone)
    await state.clear()
    await message.answer(f"Номер {phone} добавлен в очередь. Ожидайте.")

    # Notify all admins
    admins = await get_admins()
    username = message.from_user.username or str(message.from_user.id)
    text = f"Новый номер в очереди\nПользователь: @{username}\nНомер: {phone}\nID очереди: {queue_id}"
    for admin in admins:
        try:
            await bot.send_message(
                admin["user_id"],
                text,
                reply_markup=take_cancel_kb(queue_id)
            )
        except Exception:
            pass


@dp.callback_query(F.data.startswith("take_"))
async def cb_take(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    queue_id = int(callback.data.split("_")[1])
    item = await get_queue_item(queue_id)
    if not item or item["status"] != "waiting":
        await callback.answer("Номер уже взят или отменён.", show_alert=True)
        return

    await update_queue_status(queue_id, "taken", callback.from_user.id)
    phone = item["phone"]
    user_id = item["user_id"]

    await callback.message.edit_text(
        f"Вы взяли номер {phone}\nПользователь: @{item['username'] or user_id}",
        reply_markup=request_code_kb(queue_id)
    )
    await callback.answer()

    try:
        await bot.send_message(
            user_id,
            f"Ваш номер {phone} взят администратором ожидайте поступление кода"
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("cancel_q_"))
async def cb_cancel_queue(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    queue_id = int(callback.data.split("_")[2])
    item = await get_queue_item(queue_id)
    if not item:
        await callback.answer("Не найдено.", show_alert=True)
        return
    if item["status"] not in ("waiting", "taken", "code_requested"):
        await callback.answer("Уже обработано.", show_alert=True)
        return

    await update_queue_status(queue_id, "cancelled")
    phone = item["phone"]
    user_id = item["user_id"]

    await callback.message.edit_text(f"Номер {phone} отменён.")
    await callback.answer()

    try:
        await bot.send_message(
            user_id,
            f"{phone} признан неликвидным - выдайте новый номер"
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("reqcode_"))
async def cb_reqcode(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    queue_id = int(callback.data.split("_")[1])
    item = await get_queue_item(queue_id)
    if not item or item["status"] != "taken" or item["admin_id"] != callback.from_user.id:
        await callback.answer("Недоступно.", show_alert=True)
        return

    await update_queue_status(queue_id, "code_requested")
    phone = item["phone"]
    user_id = item["user_id"]

    await callback.message.edit_text(
        f"Запрошен код для {phone}\nОжидайте код от пользователя.",
        reply_markup=None
    )
    await callback.answer()

    # Send message that user must reply to
    try:
        await bot.send_message(
            user_id,
            "Введите код из смс ответом на это сообщение"
        )
    except Exception:
        pass


# Handle code as reply
@dp.message(F.reply_to_message)
async def process_code_reply(message: Message, state: FSMContext):
    if not message.reply_to_message or not message.reply_to_message.text:
        return
    if "Введите код из смс ответом на это сообщение" not in message.reply_to_message.text:
        return
    if await is_blocked(message.from_user.id):
        return

    code = message.text.strip()
    # Find active queue for this user in code_requested
    import aiosqlite
    from config import DATABASE_PATH
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM queue WHERE user_id = ? AND status = 'code_requested' ORDER BY created_at DESC LIMIT 1",
            (message.from_user.id,)
        ) as cursor:
            item = await cursor.fetchone()

    if not item:
        await message.answer("Нет активного запроса кода.")
        return

    queue_id = item["id"]
    admin_id = item["admin_id"]
    phone = item["phone"]

    try:
        await bot.send_message(
            admin_id,
            f"Код для номера {phone}:\n<code>{code}</code>\nОт пользователя @{message.from_user.username or message.from_user.id}",
            reply_markup=accept_reject_kb(queue_id)
        )
        await message.answer("Код отправлен администратору.")
    except Exception as e:
        await message.answer("Ошибка отправки кода.")
        logger.error(e)


@dp.callback_query(F.data.startswith("accept_"))
async def cb_accept(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    queue_id = int(callback.data.split("_")[1])
    item = await get_queue_item(queue_id)
    if not item or item["status"] != "code_requested" or item["admin_id"] != callback.from_user.id:
        await callback.answer("Недоступно.", show_alert=True)
        return

    price = await get_price()
    await update_queue_status(queue_id, "completed")
    user_id = item["user_id"]
    phone = item["phone"]

    await add_earned(user_id, price)

    await callback.message.edit_text(f"Номер {phone} принят. Начислено {price}$ пользователю.")
    await callback.answer()

    try:
        await bot.send_message(
            user_id,
            f"Номер был успешно передан администратору на баланс начислено - {price}$"
        )
    except Exception:
        pass


@dp.callback_query(F.data.startswith("reject_"))
async def cb_reject(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    queue_id = int(callback.data.split("_")[1])
    item = await get_queue_item(queue_id)
    if not item or item["status"] not in ("code_requested", "taken") or item["admin_id"] != callback.from_user.id:
        await callback.answer("Недоступно.", show_alert=True)
        return

    await update_queue_status(queue_id, "rejected")
    phone = item["phone"]
    user_id = item["user_id"]

    await callback.message.edit_text(f"Номер {phone} отклонён.")
    await callback.answer()

    try:
        await bot.send_message(
            user_id,
            f"{phone} признан неликвидным - выдайте новый номер"
        )
    except Exception:
        pass


# ========== PROFILE ==========
@dp.callback_query(F.data == "profile")
async def cb_profile(callback: CallbackQuery):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    user = await ensure_user(callback.from_user.id, callback.from_user.username)
    username = user["username"] or callback.from_user.username or str(callback.from_user.id)
    text = (
        f"<b>Профиль</b>\n"
        f"Никнейм: @{username}\n"
        f"Заработано $: {user['earned']:.2f}\n"
        f"Количество успешных номеров: {user['successful_numbers']}"
    )
    await callback.message.answer(text)
    await callback.answer()


# ========== BALANCE ==========
@dp.callback_query(F.data == "balance")
async def cb_balance(callback: CallbackQuery):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    user = await ensure_user(callback.from_user.id, callback.from_user.username)
    text = f"<b>Баланс</b>\nВаш баланс: {user['balance']:.2f}$"
    await callback.message.answer(text, reply_markup=balance_kb())
    await callback.answer()


@dp.callback_query(F.data == "create_withdraw")
async def cb_create_withdraw(callback: CallbackQuery):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    user = await get_user(callback.from_user.id)
    if not user or user["balance"] <= 0:
        await callback.answer("Баланс равен 0.", show_alert=True)
        return
    amount = user["balance"]
    wid = await create_withdrawal(callback.from_user.id, amount)
    await set_balance(callback.from_user.id, 0)
    await callback.message.answer(f"Заявка на вывод {amount:.2f}$ создана.")
    await callback.answer()

    # Notify admins
    admins = await get_admins()
    username = user["username"] or str(callback.from_user.id)
    for admin in admins:
        try:
            await bot.send_message(
                admin["user_id"],
                f"Новая заявка на вывод\nПользователь: @{username}\nСумма: {amount:.2f}$\nID: {wid}",
                reply_markup=withdraw_action_kb(wid)
            )
        except Exception:
            pass


@dp.callback_query(F.data == "reset_balance")
async def cb_reset_balance(callback: CallbackQuery):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    await callback.message.answer(
        "Вы уверены, что хотите обнулить баланс?",
        reply_markup=confirm_reset_kb()
    )
    await callback.answer()


@dp.callback_query(F.data == "confirm_reset")
async def cb_confirm_reset(callback: CallbackQuery):
    await set_balance(callback.from_user.id, 0)
    await callback.message.edit_text("Баланс обнулён.")
    await callback.answer()


@dp.callback_query(F.data == "cancel_reset")
async def cb_cancel_reset(callback: CallbackQuery):
    await callback.message.edit_text("Обнуление отменено.")
    await callback.answer()


# ========== QUEUE ==========
@dp.callback_query(F.data == "queue")
async def cb_queue(callback: CallbackQuery):
    if await is_blocked(callback.from_user.id):
        await callback.answer("Вы заблокированы.", show_alert=True)
        return
    count = await get_queue_count()
    items = await get_queue()
    text = f"<b>Общая очередь</b>\nКоличество номеров в очереди: {count}\n\n"
    if items:
        for item in items:
            uname = item["username"] or str(item["user_id"])
            text += f"@{uname}\n"
    else:
        text += "Очередь пуста."
    await callback.message.answer(text)
    await callback.answer()


# ========== ADMIN: BROADCAST ==========
@dp.callback_query(F.data == "admin_broadcast")
async def cb_broadcast(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_broadcast)
    await callback.message.answer("Отправьте текстовое сообщение чтобы начать рассылку")
    await callback.answer()


@dp.message(AdminStates.waiting_broadcast)
async def process_broadcast(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await state.clear()
        return
    text = message.text
    await state.clear()
    users = await get_all_users()
    success = 0
    fail = 0
    for u in users:
        if u["is_blocked"]:
            continue
        try:
            await bot.send_message(u["user_id"], text)
            success += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.05)
    await message.answer(f"Рассылка завершена.\nУспешно: {success}\nОшибок: {fail}")


# ========== ADMIN: USERS ==========
@dp.callback_query(F.data == "admin_users")
async def cb_users(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    users = await get_all_users()
    text = "<b>Пользователи</b>\n\n"
    for u in users:
        # Skip bot itself if any, but bot has no user entry usually
        uname = u["username"] or "нет"
        text += f"@{uname} | ID: {u['user_id']} | Баланс: {u['balance']:.2f}$\n"
    if len(text) > 4000:
        text = text[:4000] + "\n..."
    await callback.message.answer(text, reply_markup=back_to_panel())
    await callback.answer()


# ========== ADMIN: ADMINS LIST ==========
@dp.callback_query(F.data == "admin_admins")
async def cb_admins_list(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    admins = await get_admins()
    text = "<b>Администраторы</b>\n\n"
    for a in admins:
        uname = a["username"] or "нет"
        owner_mark = " (владелец)" if a["user_id"] == OWNER_ID else ""
        text += f"@{uname} | ID: {a['user_id']} | Баланс: {a['balance']:.2f}${owner_mark}\n"
    await callback.message.answer(text, reply_markup=back_to_panel())
    await callback.answer()


# ========== ADMIN: WITHDRAWALS ==========
@dp.callback_query(F.data == "admin_withdrawals")
async def cb_withdrawals(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    wds = await get_pending_withdrawals()
    if not wds:
        await callback.message.answer("Нет активных заявок на вывод.", reply_markup=back_to_panel())
        await callback.answer()
        return
    for w in wds:
        uname = w["username"] or str(w["user_id"])
        text = f"@{uname}\nСумма: {w['amount']:.2f}$"
        await callback.message.answer(text, reply_markup=withdraw_action_kb(w["id"]))
    await callback.answer()


@dp.callback_query(F.data.startswith("pay_w_"))
async def cb_pay_w(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    wid = int(callback.data.split("_")[2])
    w = await get_withdrawal(wid)
    if not w or w["status"] != "pending":
        await callback.answer("Заявка уже обработана.", show_alert=True)
        return
    await update_withdrawal(wid, "paid")
    await callback.message.edit_text(
        f"Заявка @{w['username'] or w['user_id']} на {w['amount']:.2f}$ оплачена."
    )
    await callback.answer()
    try:
        await bot.send_message(w["user_id"], f"Ваша заявка на вывод {w['amount']:.2f}$ оплачена.")
    except Exception:
        pass


@dp.callback_query(F.data.startswith("cancel_w_"))
async def cb_cancel_w(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    wid = int(callback.data.split("_")[2])
    w = await get_withdrawal(wid)
    if not w or w["status"] != "pending":
        await callback.answer("Заявка уже обработана.", show_alert=True)
        return
    await update_withdrawal(wid, "cancelled")
    await update_balance(w["user_id"], w["amount"])
    await callback.message.edit_text(
        f"Заявка @{w['username'] or w['user_id']} на {w['amount']:.2f}$ отменена. Баланс возвращён."
    )
    await callback.answer()
    try:
        await bot.send_message(
            w["user_id"],
            f"Ваша заявка на вывод {w['amount']:.2f}$ отменена. Баланс возвращён."
        )
    except Exception:
        pass


# ========== ADMIN: PRICE ==========
@dp.callback_query(F.data == "admin_price")
async def cb_price(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    current = await get_price()
    await state.set_state(AdminStates.waiting_price)
    await callback.message.answer(f"Текущий прайс: {current}$\nВведите прайс за номер (только цифры):")
    await callback.answer()


@dp.message(AdminStates.waiting_price)
async def process_price(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await state.clear()
        return
    try:
        price = float(message.text.strip().replace(",", "."))
        if price < 0:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректное число.")
        return
    await set_price(price)
    await state.clear()
    await message.answer(f"Прайс установлен: {price}$")


# ========== ADMIN: MANAGE ADMINS ==========
@dp.callback_query(F.data == "admin_manage_admins")
async def cb_manage_admins(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    if not await is_owner(callback.from_user.id):
        await callback.answer("Только владелец может управлять администраторами.", show_alert=True)
        return

    admins = await get_admins()
    text = "<b>Управление администраторами</b>\n\n"
    builder = InlineKeyboardBuilder()
    for a in admins:
        if a["user_id"] == OWNER_ID:
            continue
        uname = a["username"] or str(a["user_id"])
        text += f"@{uname} | ID: {a['user_id']} | Баланс: {a['balance']:.2f}$\n"
        builder.row(
            InlineKeyboardButton(
                text=f"Удалить @{uname}",
                callback_data=f"deladmin_{a['user_id']}"
            )
        )
    builder.row(InlineKeyboardButton(text="Добавить администратора", callback_data="add_admin"))
    builder.row(InlineKeyboardButton(text="Назад в панель", callback_data="admin_panel"))
    await callback.message.answer(text, reply_markup=builder.as_markup())
    await callback.answer()


@dp.callback_query(F.data == "add_admin")
async def cb_add_admin(callback: CallbackQuery, state: FSMContext):
    if not await is_owner(callback.from_user.id):
        await callback.answer("Только владелец.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_add_admin)
    await callback.message.answer("Отправьте ID пользователя (число) или перешлите сообщение от него, чтобы добавить в администраторы.")
    await callback.answer()


@dp.message(AdminStates.waiting_add_admin)
async def process_add_admin(message: Message, state: FSMContext):
    if not await is_owner(message.from_user.id):
        await state.clear()
        return
    user_id = None
    username = None
    if message.forward_from:
        user_id = message.forward_from.id
        username = message.forward_from.username
    else:
        try:
            user_id = int(message.text.strip())
        except ValueError:
            await message.answer("Отправьте числовой ID или перешлите сообщение.")
            return

    await ensure_user(user_id, username)
    await set_admin(user_id, 1)
    await state.clear()
    await message.answer(f"Пользователь {user_id} добавлен в администраторы.")


@dp.callback_query(F.data.startswith("deladmin_"))
async def cb_del_admin(callback: CallbackQuery):
    if not await is_owner(callback.from_user.id):
        await callback.answer("Только владелец.", show_alert=True)
        return
    target_id = int(callback.data.split("_")[1])
    if target_id == OWNER_ID:
        await callback.answer("Нельзя удалить владельца.", show_alert=True)
        return
    await set_admin(target_id, 0)
    await callback.message.answer(f"Администратор {target_id} удалён.")
    await callback.answer()


# ========== ADMIN: BLOCK ==========
@dp.callback_query(F.data == "admin_block")
async def cb_block(callback: CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    users = await get_all_users()
    text = "<b>Блокировка пользователей</b>\nВыберите пользователя:\n\n"
    builder = InlineKeyboardBuilder()
    count = 0
    for u in users:
        if u["user_id"] == OWNER_ID or u["user_id"] == callback.from_user.id:
            continue
        if count >= 20:
            break
        uname = u["username"] or str(u["user_id"])
        status = " [заблокирован]" if u["is_blocked"] else ""
        text += f"@{uname} | ID: {u['user_id']} | {u['balance']:.2f}${status}\n"
        action = "unblock" if u["is_blocked"] else "block"
        builder.row(
            InlineKeyboardButton(
                text=f"{'Разблок' if u['is_blocked'] else 'Блок'} @{uname}",
                callback_data=f"{action}_{u['user_id']}"
            )
        )
        count += 1
    builder.row(InlineKeyboardButton(text="Назад в панель", callback_data="admin_panel"))
    await callback.message.answer(text[:4000], reply_markup=builder.as_markup())
    await callback.answer()


@dp.callback_query(F.data.startswith("block_"))
async def cb_do_block(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    target = int(callback.data.split("_")[1])
    if target == OWNER_ID:
        await callback.answer("Нельзя заблокировать владельца.", show_alert=True)
        return
    await block_user(target, 1)
    await callback.answer("Пользователь заблокирован.", show_alert=True)
    await callback.message.answer(f"Пользователь {target} заблокирован.")


@dp.callback_query(F.data.startswith("unblock_"))
async def cb_do_unblock(callback: CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("Нет доступа.", show_alert=True)
        return
    target = int(callback.data.split("_")[1])
    await block_user(target, 0)
    await callback.answer("Пользователь разблокирован.", show_alert=True)
    await callback.message.answer(f"Пользователь {target} разблокирован.")


async def main():
    if not BOT_TOKEN or BOT_TOKEN == "your_bot_token_here":
        print("Укажите BOT_TOKEN в .env")
        return
    if not OWNER_ID:
        print("Укажите OWNER_ID в .env")
        return
    await init_db()
    logger.info("Bot starting...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
