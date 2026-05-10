from aiogram.fsm.state import StatesGroup, State


class SendContactState(StatesGroup):
    wait_for_contact = State()