from aiogram import Router

from handlers import my_tasks
from . import callbacks, settings, status, task_handler, text_handlers, adminhandler

def get_handlers_router() -> Router:
    router = Router()
    
    router.include_router(text_handlers.router)
    router.include_router(callbacks.router)
    router.include_router(status.router)
    router.include_router(my_tasks.router)
    router.include_router(settings.router)
    router.include_router(adminhandler.router)
    router.include_router(task_handler.router)
    

    return router
