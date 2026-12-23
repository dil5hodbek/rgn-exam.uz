"""A new password signs the account out everywhere else: tokens issued before
the change stop working, on every path that changes a password."""
from datetime import timedelta

from redis.asyncio import Redis
from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_token, decode_token, hash_password
from app.models import Role, User

PHONE = "+998901112244"
OLD, NEW = "Passw0rd!", "NewPassw0rd!"
ME, REFRESH = "/api/v1/auth/me", "/api/v1/auth/refresh"


async def register(client) -> dict:
    """Sign up and return the cookies the first device now holds."""
    response = await client.post("/api/v1/auth/register", json={
        "first_name": "Ali", "last_name": "Valiyev", "phone_number": PHONE,
        "password": OLD, "confirm_password": OLD,
    })
    assert response.status_code == 201, response.text
    return dict(client.cookies)


async def login(client, identifier, password) -> dict:
    client.cookies.clear()
    response = await client.post("/api/v1/auth/login", json={"phone_number": identifier, "password": password})
    assert response.status_code == 200, response.text
    return dict(client.cookies)


def use(client, cookies: dict) -> None:
    client.cookies.clear()
    for name, value in cookies.items():
        client.cookies.set(name, value)


async def assert_signed_out(client, cookies: dict) -> None:
    use(client, cookies)
    assert (await client.get(ME)).status_code == 401
    assert (await client.post(REFRESH)).status_code == 401


async def change_password(client) -> None:
    response = await client.post("/api/v1/auth/me/password", json={"current_password": OLD, "new_password": NEW})
    assert response.status_code == 200, response.text


async def test_changing_password_signs_out_other_devices(client):
    other_device = await register(client)
    await login(client, PHONE, OLD)
    await change_password(client)
    await assert_signed_out(client, other_device)


async def test_changing_password_keeps_this_device_signed_in(client):
    await register(client)
    before = client.cookies["access_token"]
    await change_password(client)
    assert client.cookies["access_token"] != before
    assert (await client.get(ME)).status_code == 200
    assert (await client.post(REFRESH)).status_code == 200


async def test_changing_password_keeps_the_telegram_session_cap(client, db_session):
    await register(client)
    user = await db_session.scalar(select(User))
    cap = decode_token(client.cookies["access_token"])["exp"] + 600
    client.cookies.clear()
    client.cookies.set("access_token", create_token(str(user.id), "access", timedelta(hours=1), session_until=cap))
    response = await client.post("/api/v1/auth/me/password", json={"current_password": OLD, "new_password": NEW})
    assert response.status_code == 200
    issued = response.cookies
    assert decode_token(issued["access_token"])["session_until"] == cap
    assert decode_token(issued["refresh_token"], "refresh")["session_until"] == cap


async def test_forgot_password_signs_out_every_device(client, db_session):
    device = await register(client)
    user = await db_session.scalar(select(User))
    async with Redis.from_url(settings.redis_url, decode_responses=True) as redis:
        await redis.setex("password-reset:tok-revocation", 600, str(user.id))
    client.cookies.clear()
    response = await client.post("/api/v1/auth/forgot-password/reset", json={
        "reset_token": "tok-revocation", "password": NEW, "confirm_password": NEW,
    })
    assert response.status_code == 200, response.text
    await assert_signed_out(client, device)
    await login(client, PHONE, NEW)
    assert (await client.get(ME)).status_code == 200


async def test_examiner_setting_a_password_signs_the_student_out(client, db_session):
    device = await register(client)
    student = await db_session.scalar(select(User))
    db_session.add(User(first_name="Ex", last_name="Aminer", phone_number="+998901110099",
                        password_hash=hash_password(OLD), role=Role.EXAMINER))
    await db_session.commit()
    examiner = await login(client, "+998901110099", OLD)

    # Other edits leave the student signed in.
    url = f"/api/v1/examiner/students/{student.id}"
    assert (await client.patch(url, json={"username": "ali.v"})).status_code == 200
    use(client, device)
    assert (await client.get(ME)).status_code == 200

    use(client, examiner)
    assert (await client.patch(url, json={"password": "yangi1"})).status_code == 200
    await assert_signed_out(client, device)
    use(client, examiner)
    assert (await client.get(ME)).status_code == 200


async def test_browser_handoff_code_dies_with_the_old_password(client):
    await register(client)
    code = (await client.post("/api/v1/auth/handoff")).json()["code"]
    await change_password(client)
    client.cookies.clear()
    assert (await client.post("/api/v1/auth/handoff/complete", json={"token": code})).status_code == 401


async def test_sessions_from_before_this_release_work_until_a_password_change(client, db_session):
    """Tokens issued before versions existed carry none: the release itself
    must not sign anybody out, but the next password change must."""
    await register(client)
    current = dict(client.cookies)
    user = await db_session.scalar(select(User))
    legacy = {
        "access_token": create_token(str(user.id), "access", timedelta(hours=1)),
        "refresh_token": create_token(str(user.id), "refresh", timedelta(days=1)),
    }
    use(client, legacy)
    assert (await client.get(ME)).status_code == 200
    use(client, current)
    await change_password(client)
    await assert_signed_out(client, legacy)
