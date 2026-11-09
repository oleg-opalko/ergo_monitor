from aiogram.fsm.state import State, StatesGroup


class AddPointStates(StatesGroup):
    name = State()
    location = State()
    notes = State()
    ergo_model = State()


class ImouAuthStates(StatesGroup):
    app_id = State()
    app_secret = State()


class AddAgentNetworkStates(StatesGroup):
    label = State()
    model = State()
    ssid = State()
    password = State()

