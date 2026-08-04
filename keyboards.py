from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Сдать макс", callback_data="submit_max"))
    builder.row(
        InlineKeyboardButton(text="Профиль", callback_data="profile"),
        InlineKeyboardButton(text="Баланс", callback_data="balance")
    )
    builder.row(InlineKeyboardButton(text="Общая очередь", callback_data="queue"))
    return builder.as_markup()


def admin_panel() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Рассылка", callback_data="admin_broadcast"))
    builder.row(InlineKeyboardButton(text="Пользователи", callback_data="admin_users"))
    builder.row(InlineKeyboardButton(text="Администраторы", callback_data="admin_admins"))
    builder.row(InlineKeyboardButton(text="Заявки на вывод", callback_data="admin_withdrawals"))
    builder.row(InlineKeyboardButton(text="Изменить прайс", callback_data="admin_price"))
    builder.row(InlineKeyboardButton(text="Добавление / удаление - Администраторов", callback_data="admin_manage_admins"))
    builder.row(InlineKeyboardButton(text="Блокировка пользователей", callback_data="admin_block"))
    return builder.as_markup()


def take_cancel_kb(queue_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Взять", callback_data=f"take_{queue_id}"),
        InlineKeyboardButton(text="Отменить", callback_data=f"cancel_q_{queue_id}")
    )
    return builder.as_markup()


def request_code_kb(queue_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Запросить код", callback_data=f"reqcode_{queue_id}"))
    builder.row(InlineKeyboardButton(text="Отменить", callback_data=f"cancel_q_{queue_id}"))
    return builder.as_markup()


def accept_reject_kb(queue_id: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Принять", callback_data=f"accept_{queue_id}"),
        InlineKeyboardButton(text="Отменить", callback_data=f"reject_{queue_id}")
    )
    return builder.as_markup()


def balance_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Создать заявку на вывод", callback_data="create_withdraw"))
    builder.row(InlineKeyboardButton(text="Обнулить баланс", callback_data="reset_balance"))
    return builder.as_markup()


def withdraw_action_kb(wid: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Оплатить", callback_data=f"pay_w_{wid}"),
        InlineKeyboardButton(text="Отменить", callback_data=f"cancel_w_{wid}")
    )
    return builder.as_markup()


def confirm_reset_kb() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(
        InlineKeyboardButton(text="Подтвердить обнуление", callback_data="confirm_reset"),
        InlineKeyboardButton(text="Отмена", callback_data="cancel_reset")
    )
    return builder.as_markup()


def back_to_panel() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="Назад в панель", callback_data="admin_panel"))
    return builder.as_markup()
