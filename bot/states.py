from aiogram.fsm.state import State, StatesGroup


class AnonChatStates(StatesGroup):
    waiting_santa_question = State()
    waiting_target_reply = State()
