from fastapi import Request
from sqladmin.authentication import AuthenticationBackend

class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request):
        form = await request.form()

        username = str(form.get("username") or "").strip()
        password = str(form.get("password") or "")

        if username == password:
            request.session.update({"admin_logged_in": True})
            return True
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        return request.session.get("admin_logged_in") is True