from aiogram.fsm.state import State, StatesGroup


class UserStates(StatesGroup):
    waiting_phone = State()
    waiting_code = State()


class AdminStates(StatesGroup):
    waiting_broadcast = State()
    waiting_price = State()
    waiting_add_admin = State()
    waiting_block_user = State()
