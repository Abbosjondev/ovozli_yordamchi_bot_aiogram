import os

from dotenv import load_dotenv
from fastapi import FastAPI
from sqladmin import Admin

from admin.views import ChannelAdmin, UserAdmin, PlanAdmin, PriceAdmin, ConfigAdmin
from admin.auth import AdminAuth
from admin.db_session import engine


load_dotenv()

ADMIN_SECRET_KEY = os.getenv("ADMIN_SECRET_KEY", "").strip()
if not ADMIN_SECRET_KEY:
    raise RuntimeError("ADMIN_SECRET_KEY is required for admin session security")


app = FastAPI(title="My Admin Panel")


authentication_backend = AdminAuth(
    secret_key=ADMIN_SECRET_KEY,
)

admin = Admin(
    app=app,
    engine=engine,
    title="My Admin Panel",
    authentication_backend=authentication_backend,
    base_url='/'
)

admin.add_view(UserAdmin)
admin.add_view(PlanAdmin)
admin.add_view(PriceAdmin)
admin.add_view(ConfigAdmin)
admin.add_view(ChannelAdmin)