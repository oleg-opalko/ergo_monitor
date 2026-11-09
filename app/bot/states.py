from aiogram.fsm.state import State, StatesGroup


class AddPointStates(StatesGroup):
    name = State()
    location = State()
    notes = State()


class ImouAuthStates(StatesGroup):
    app_id = State()
    app_secret = State()

