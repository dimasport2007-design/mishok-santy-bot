from bot.handlers.everyday import router as everyday_router
from bot.handlers.everyday_games import router as everyday_games_router
from bot.handlers.fun import router as fun_router
from bot.handlers.group import router as group_router
from bot.handlers.observer import router as observer_router
from bot.handlers.private import router as private_router
from bot.handlers.switch import router as switch_router

__all__ = [
    "everyday_games_router",
    "everyday_router",
    "fun_router",
    "group_router",
    "observer_router",
    "private_router",
    "switch_router",
]
