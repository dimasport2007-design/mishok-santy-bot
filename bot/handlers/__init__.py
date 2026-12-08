from bot.handlers.fun import router as fun_router
from bot.handlers.group import router as group_router
from bot.handlers.observer import router as observer_router
from bot.handlers.private import router as private_router

__all__ = ["fun_router", "group_router", "observer_router", "private_router"]
