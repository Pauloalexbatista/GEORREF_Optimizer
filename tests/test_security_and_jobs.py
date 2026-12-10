import asyncio
import time
import httpx


def test_admin_user_item_has_no_password_plain():
    from backend.api.admin_users import AdminUserItem

    assert "password_plain" not in AdminUserItem.model_fields


def test_motoristas_webapp_requires_auth_and_rejects_default_admin123(monkeypatch):
    import motoristas_webapp.backend.app as driver_app

    monkeypatch.setattr(driver_app, "MASTER_MANAGER_PASSWORD", "")

    async def _run():
        transport = httpx.ASGITransport(app=driver_app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r_dash = await client.get("/api/manager/dashboard")
            assert r_dash.status_code == 401

            r_drv = await client.get("/api/driver/data", params={"driver_id": 1})
            assert r_drv.status_code == 401

            r_login = await client.post("/api/login", json={"company_key": "admin123", "pin": "admin123"})
            assert r_login.status_code == 401

    asyncio.run(_run())


def test_motoristas_webapp_manager_login_sets_session_cookie(monkeypatch):
    import motoristas_webapp.backend.app as driver_app

    monkeypatch.setattr(driver_app, "MASTER_MANAGER_PASSWORD", "super-secret-mgr")

    async def _run():
        transport = httpx.ASGITransport(app=driver_app.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            r_login = await client.post("/api/login", json={"company_key": "", "pin": "super-secret-mgr"})
            assert r_login.status_code == 200
            body = r_login.json()
            assert body["role"] == "manager"
            assert "georoute_driver_session" in r_login.cookies

            r_dash = await client.get("/api/manager/dashboard")
            assert r_dash.status_code == 200

    asyncio.run(_run())


def test_solver_jobs_lifecycle():
    from backend.api.solver_jobs import submit_solver_job, get_solver_job

    job_id = submit_solver_job(empresa_id=1, project_id=999, fn=lambda: {"routes": [], "ok": True})
    for _ in range(30):
        job = get_solver_job(job_id)
        if job and job["status"] == "completed":
            break
        time.sleep(0.05)
    job = get_solver_job(job_id)
    assert job is not None
    assert job["status"] == "completed"
    assert job["result"] == {"routes": [], "ok": True}

    err_job_id = submit_solver_job(empresa_id=1, project_id=999, fn=lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    for _ in range(30):
        err_job = get_solver_job(err_job_id)
        if err_job and err_job["status"] == "failed":
            break
        time.sleep(0.05)
    err_job = get_solver_job(err_job_id)
    assert err_job is not None
    assert err_job["status"] == "failed"
    assert "boom" in err_job["error"]


def test_google_budget_uses_sqlite():
    from utils.google_routes_engine import check_google_budget

    assert isinstance(check_google_budget(), bool)
