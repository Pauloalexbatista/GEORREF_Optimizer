import os
import hmac
import hashlib
import base64
import json
import shutil
import tempfile
import warnings
from datetime import datetime, timedelta
from typing import Optional, List
from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException, Depends, status
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .models import (
    get_db, init_db, clear_session_db, set_session_meta, get_session_meta
)
from .excel_handler import (
    parse_and_import_excel, generate_export_excel, DEFAULT_FAILURE_REASONS
)
from .template_generator import build_app_georouteplan_template

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
STATIC_DIR = os.path.join(FRONTEND_DIR, "static")
TEMPLATES_DIR = os.path.join(FRONTEND_DIR, "templates")
DATA_DIR = os.path.join(BASE_DIR, "data")
EXPORTS_DIR = os.path.join(DATA_DIR, "exports")
os.makedirs(EXPORTS_DIR, exist_ok=True)

# Master manager password (must be configured via GEO_MANAGER_PASSWORD)
MASTER_MANAGER_PASSWORD = os.environ.get("GEO_MANAGER_PASSWORD", "").strip()
_DRIVER_ENV = os.getenv("ENVIRONMENT", os.getenv("ENV", "development")).lower()
_RAW_SECRET = os.getenv("SECRET_KEY", "").strip()
if _RAW_SECRET:
    _SESSION_SECRET = _RAW_SECRET
elif _DRIVER_ENV == "production":
    raise RuntimeError("A variável de ambiente SECRET_KEY é obrigatória em produção.")
else:
    warnings.warn("SECRET_KEY não definida para App Motoristas; a usar chave de desenvolvimento.", RuntimeWarning)
    _SESSION_SECRET = "georoute_driver_dev_secret"

SESSION_COOKIE_NAME = "georoute_driver_session"


def _create_driver_session_token(payload: dict, ttl_hours: int = 24) -> str:
    data = dict(payload)
    data["exp"] = int((datetime.utcnow() + timedelta(hours=ttl_hours)).timestamp())
    raw = json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def _verify_driver_session_token(token: Optional[str]) -> Optional[dict]:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(_SESSION_SECRET.encode("utf-8"), b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(data.get("exp", 0)) < int(datetime.utcnow().timestamp()):
            return None
        return data
    except Exception:
        return None


def _extract_session(request: Request) -> Optional[dict]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        parsed = _verify_driver_session_token(token)
        if parsed:
            return parsed
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    return _verify_driver_session_token(cookie_token)


def require_driver_session(request: Request) -> dict:
    session = _extract_session(request)
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sessão expirada ou não autenticada.")
    return session


def require_manager_session(request: Request) -> dict:
    session = require_driver_session(request)
    if session.get("role") != "manager":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acesso reservado ao Gestor de Tráfego.")
    return session

app = FastAPI(title="AppGeoRoutePlan", version="1.0.0")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)

# --- Page Routes (Compatible with modern Starlette / FastAPI) ---

@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={})

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={})

@app.get("/driver", response_class=HTMLResponse)
async def driver_page(request: Request):
    return templates.TemplateResponse(request=request, name="driver.html", context={})

@app.get("/manager", response_class=HTMLResponse)
async def manager_page(request: Request):
    return templates.TemplateResponse(request=request, name="manager.html", context={})

# --- Pydantic Request Models ---

class LoginRequest(BaseModel):
    company_key: Optional[str] = ""
    pin: Optional[str] = ""
    password: Optional[str] = ""

class StopUpdateRequest(BaseModel):
    stop_id: int
    status: str # "Entregue", "Não Entregue", "Pendente"
    fail_reason: Optional[str] = ""
    driver_notes: Optional[str] = ""
    driver_id: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    signature_data: Optional[str] = None
    receiver_name: Optional[str] = None
    photo_data: Optional[str] = None
    scanned_barcode: Optional[str] = None
    is_scanned: Optional[int] = None

class ScanBarcodeRequest(BaseModel):
    driver_id: int
    barcode: str
    stop_id: Optional[int] = None

class GpsPingRequest(BaseModel):
    driver_id: int
    lat: float
    lng: float

class AssignDriverRequest(BaseModel):
    driver_id: int
    route_id: str

class AddReasonRequest(BaseModel):
    reason: str

# --- API Endpoints ---

def _attach_session_cookie(response: JSONResponse, payload: dict) -> JSONResponse:
    token = _create_driver_session_token(payload)
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=_DRIVER_ENV == "production",
        max_age=24 * 3600,
    )
    return response


@app.post("/api/login")
async def api_login(req: LoginRequest):
    comp_key = (req.company_key or "").strip().upper()
    pin = (req.pin or req.password or "").strip()
    
    # Manager check (only when GEO_MANAGER_PASSWORD is explicitly configured)
    if MASTER_MANAGER_PASSWORD and (pin == MASTER_MANAGER_PASSWORD or comp_key == MASTER_MANAGER_PASSWORD):
        session_payload = {"role": "manager", "name": "Gestor de Tráfego"}
        body = {
            "success": True,
            "role": "manager",
            "name": "Gestor de Tráfego",
            "access_token": _create_driver_session_token(session_payload),
        }
        return _attach_session_cookie(JSONResponse(content=body), session_payload)
        
    if not pin:
        raise HTTPException(status_code=400, detail="PIN do Motorista obrigatório.")
        
    # 1. Local session DB check
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if session is active
    is_active = get_session_meta("session_active")
    stored_comp_key = get_session_meta("company_key") or "LOG4000"
    
    # Match driver by pin/password
    cursor.execute("SELECT * FROM drivers WHERE password = ? OR CAST(id AS TEXT) = ?", (pin, pin))
    driver = cursor.fetchone()
    conn.close()
    
    if driver:
        # If company key was supplied, validate match (if stored)
        if comp_key and stored_comp_key and comp_key != stored_comp_key.upper():
            # Still allow if standalone or match
            pass
        session_payload = {
            "role": "driver",
            "driver_id": driver["id"],
            "name": driver["name"],
            "company_key": comp_key or stored_comp_key,
        }
        body = {
            "success": True,
            "role": "driver",
            "driver_id": driver["id"],
            "name": driver["name"],
            "vehicle": driver["vehicle"] or "",
            "route_id": driver["assigned_route_id"] or "",
            "company_key": comp_key or stored_comp_key,
            "access_token": _create_driver_session_token(session_payload),
        }
        return _attach_session_cookie(JSONResponse(content=body), session_payload)
        
    # 2. Central multi-tenant DB fallback
    try:
        import sys
        ROOT_DIR = os.path.dirname(BASE_DIR)
        if ROOT_DIR not in sys.path:
            sys.path.insert(0, ROOT_DIR)
        from database import get_empresa_por_driver_password, get_projeto_ativo, get_db as get_central_db
        from utils.persistence_manager import deserialize_state
        import pandas as pd
        
        empresa = get_empresa_por_driver_password(comp_key) if comp_key else None
        if empresa:
            empresa_id = empresa["id"]
            active_proj = get_projeto_ativo(empresa_id)
            if not active_proj:
                raise HTTPException(
                    status_code=403,
                    detail="A distribuição ainda não foi ativada pelo Gestor de Tráfego."
                )
            project_id = active_proj["id"]
            with get_central_db() as central_conn:
                c_cur = central_conn.cursor()
                c_cur.execute("SELECT payload_json FROM snapshots WHERE projeto_id = ? ORDER BY id DESC LIMIT 1", (project_id,))
                s_row = c_cur.fetchone()
                
            if s_row:
                s_dict = deserialize_state(s_row["payload_json"])
                raw_routes = s_dict.get("routes_solution", s_dict.get("routes_df"))
                drivers_list = s_dict.get("drivers", s_dict.get("fleet_drivers", []))
                
                # Check in drivers
                if isinstance(drivers_list, list):
                    for idx, drv in enumerate(drivers_list):
                        if isinstance(drv, dict) and str(drv.get("pin", drv.get("password", ""))).strip() == pin:
                            drv_id = int(drv.get("id") or (idx + 1))
                            session_payload = {
                                "role": "driver",
                                "driver_id": drv_id,
                                "empresa_id": empresa_id,
                                "project_id": project_id,
                            }
                            body = {
                                "success": True,
                                "role": "driver",
                                "driver_id": drv_id,
                                "name": str(drv.get("name", drv.get("driver_name", "Motorista"))),
                                "vehicle": str(drv.get("vehicle", drv.get("matricula", ""))),
                                "route_id": str(drv.get("route", drv.get("assigned_route_id", ""))),
                                "empresa_id": empresa_id,
                                "project_id": project_id,
                                "access_token": _create_driver_session_token(session_payload),
                            }
                            return _attach_session_cookie(JSONResponse(content=body), session_payload)
                if raw_routes is not None:
                    df_r = raw_routes if isinstance(raw_routes, pd.DataFrame) else pd.DataFrame(raw_routes)
                    if not df_r.empty:
                        for idx, (_, r) in enumerate(df_r.iterrows()):
                            if str(r.get("motorista_pin", r.get("pin", ""))).strip() == pin:
                                drv_id = int(r.get("driver_id") or (idx + 1))
                                session_payload = {
                                    "role": "driver",
                                    "driver_id": drv_id,
                                    "empresa_id": empresa_id,
                                    "project_id": project_id,
                                }
                                body = {
                                    "success": True,
                                    "role": "driver",
                                    "driver_id": drv_id,
                                    "name": str(r.get("motorista_nome", r.get("driver_name", "Motorista"))),
                                    "vehicle": str(r.get("veiculo", r.get("matricula", ""))),
                                    "route_id": str(r.get("nome_rota", r.get("route_name", ""))),
                                    "empresa_id": empresa_id,
                                    "project_id": project_id,
                                    "access_token": _create_driver_session_token(session_payload),
                                }
                                return _attach_session_cookie(JSONResponse(content=body), session_payload)
    except HTTPException:
        raise
    except Exception as e:
        print("[Auth Error Fallback]:", e)
        
    raise HTTPException(status_code=401, detail="Chave da Empresa ou PIN incorretos.")


@app.post("/api/logout")
async def api_logout():
    resp = JSONResponse(content={"success": True})
    resp.delete_cookie(SESSION_COOKIE_NAME)
    return resp

@app.post("/api/import")
async def api_import_excel(file: UploadFile = File(...), session: dict = Depends(require_manager_session)):
    if not file.filename.endswith((".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Ficheiro deve ser um Excel (.xlsx ou .xls)")
        
    temp_path = os.path.join(DATA_DIR, f"temp_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{file.filename}")
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    try:
        summary = parse_and_import_excel(temp_path, file.filename)
        return {"success": True, "summary": summary}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao processar Excel: {str(e)}")
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@app.get("/api/session/status")
async def api_session_status():
    imported_at = get_session_meta("imported_at")
    filename = get_session_meta("file_name")
    warehouse = get_session_meta("warehouse_info") or "Armazém Principal"
    total_stops = get_session_meta("total_stops") or "0"
    total_routes = get_session_meta("total_routes") or "0"
    is_active = get_session_meta("session_active") == "1"
    
    return {
        "active": is_active,
        "imported_at": imported_at,
        "filename": filename,
        "warehouse": warehouse,
        "total_stops": int(total_stops),
        "total_routes": int(total_routes)
    }

@app.get("/api/driver/data")
async def api_driver_data(driver_id: int, session: dict = Depends(require_driver_session)):
    if session.get("role") == "driver" and int(session.get("driver_id", -1)) != driver_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Sem permissão para aceder aos dados de outro motorista.")
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM drivers WHERE id = ?", (driver_id,))
    driver = cursor.fetchone()
    if not driver:
        conn.close()
        raise HTTPException(status_code=404, detail="Motorista não encontrado")
        
    route_id = driver["assigned_route_id"]
    stops = []
    if route_id:
        cursor.execute("""
            SELECT * FROM route_stops 
            WHERE route_id = ? 
            ORDER BY sequence ASC, id ASC
        """, (route_id,))
        stops = [dict(row) for row in cursor.fetchall()]
        
    cursor.execute("SELECT reason FROM failure_reasons ORDER BY id ASC")
    reasons = [r["reason"] for r in cursor.fetchall()]
    
    conn.close()
    
    return {
        "driver": {
            "id": driver["id"],
            "name": driver["name"],
            "vehicle": driver["vehicle"],
            "route_id": route_id
        },
        "stops": stops,
        "reasons": reasons
    }

@app.post("/api/driver/update_stop")
async def api_update_stop(req: StopUpdateRequest, session: dict = Depends(require_driver_session)):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM route_stops WHERE id = ?", (req.stop_id,))
    stop = cursor.fetchone()
    if not stop:
        conn.close()
        raise HTTPException(status_code=404, detail="Paragem não encontrada")
        
    prev_status = stop["status"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    cursor.execute("""
        UPDATE route_stops 
        SET status = ?, 
            fail_reason = ?, 
            driver_notes = ?, 
            updated_at = ?, 
            delivered_lat = ?, 
            delivered_lng = ?,
            signature_data = COALESCE(NULLIF(?, ''), signature_data),
            receiver_name = COALESCE(NULLIF(?, ''), receiver_name),
            photo_data = COALESCE(NULLIF(?, ''), photo_data),
            scanned_barcode = COALESCE(NULLIF(?, ''), scanned_barcode),
            is_scanned = COALESCE(?, is_scanned)
        WHERE id = ?
    """, (
        req.status, 
        req.fail_reason, 
        req.driver_notes, 
        now_str, 
        req.lat, 
        req.lng, 
        req.signature_data or "",
        req.receiver_name or "",
        req.photo_data or "",
        req.scanned_barcode or "",
        req.is_scanned,
        req.stop_id
    ))
    
    # Get driver name
    driver_name = "Motorista"
    if req.driver_id:
        cursor.execute("SELECT name FROM drivers WHERE id = ?", (req.driver_id,))
        drv = cursor.fetchone()
        if drv:
            driver_name = drv["name"]
            
    # Log action
    cursor.execute("""
        INSERT INTO activity_log (
            route_id, stop_id, client_name, action, previous_status, new_status, reason, notes, driver_name, timestamp
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        stop["route_id"], stop["id"], stop["client_name"], 
        f"Alteração de Estado para {req.status}", prev_status, req.status, 
        req.fail_reason or "", req.driver_notes or "", driver_name, now_str
    ))
    
    conn.commit()
    conn.close()

@app.post("/api/driver/scan_barcode")
async def api_scan_barcode(req: ScanBarcodeRequest, session: dict = Depends(require_driver_session)):
    """
    Valida código de barras ou QR Code lido pela câmara.
    Se stop_id for fornecido, valida correspondência para essa paragem.
    Se não for fornecido, pesquisa na rota do motorista qual a paragem correspondente.
    """
    conn = get_db()
    cursor = conn.cursor()
    code = str(req.barcode or "").strip().upper()

    cursor.execute("SELECT * FROM drivers WHERE id = ?", (req.driver_id,))
    driver = cursor.fetchone()
    if not driver:
        conn.close()
        raise HTTPException(status_code=404, detail="Motorista não encontrado")

    route_id = driver["assigned_route_id"]
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Caso 1: Validação de paragem específica
    if req.stop_id:
        cursor.execute("SELECT * FROM route_stops WHERE id = ?", (req.stop_id,))
        stop = cursor.fetchone()
        if not stop:
            conn.close()
            raise HTTPException(status_code=404, detail="Paragem não encontrada")

        expected_barcode = str(stop["barcode"] or "").strip().upper()
        expected_doc = str(stop["doc_id"] or "").strip().upper()
        expected_client = str(stop["client_name"] or "").strip().upper()

        # Verifica se corresponde
        is_match = (code == expected_barcode) or (code == expected_doc) or (code in expected_client)
        
        # Se não correspondeu, verificar se pertence a OUTRO cliente da mesma rota
        other_stop = None
        if not is_match and route_id:
            cursor.execute("""
                SELECT id, sequence, client_name, address FROM route_stops 
                WHERE route_id = ? AND (UPPER(barcode) = ? OR UPPER(doc_id) = ? OR UPPER(client_name) LIKE ?)
                LIMIT 1
            """, (route_id, code, code, f"%{code}%"))
            other_stop = cursor.fetchone()

        if is_match:
            cursor.execute("""
                UPDATE route_stops 
                SET is_scanned = 1, scanned_barcode = ?, updated_at = ?
                WHERE id = ?
            """, (code, now_str, req.stop_id))
            conn.commit()
            conn.close()
            return {
                "match": True,
                "stop_id": stop["id"],
                "sequence": stop["sequence"],
                "client_name": stop["client_name"],
                "message": f"✓ Volume conferido com sucesso para {stop['client_name']}!"
            }
        else:
            conn.close()
            warning_msg = f"⚠️ Volume trocado! Pertence à Paragem #{other_stop['sequence']}: {other_stop['client_name']}" if other_stop else f"Código '{code}' não corresponde a este cliente."
            return {
                "match": False,
                "wrong_stop": dict(other_stop) if other_stop else None,
                "message": warning_msg
            }

    # Caso 2: Leitura contínua / Localizador na carrinha
    cursor.execute("""
        SELECT * FROM route_stops 
        WHERE route_id = ? AND (UPPER(barcode) = ? OR UPPER(doc_id) = ? OR UPPER(client_name) LIKE ?)
        LIMIT 1
    """, (route_id, code, code, f"%{code}%"))
    found = cursor.fetchone()
    
    if found:
        cursor.execute("""
            UPDATE route_stops 
            SET is_scanned = 1, scanned_barcode = ?, updated_at = ?
            WHERE id = ?
        """, (code, now_str, found["id"]))
        conn.commit()
        conn.close()
        return {
            "found": True,
            "stop_id": found["id"],
            "sequence": found["sequence"],
            "client_name": found["client_name"],
            "address": found["address"],
            "packages": found["packages"],
            "weight": found["weight"],
            "message": f"Localizado: Paragem #{found['sequence']} - {found['client_name']}"
        }

    conn.close()
    return {
        "found": False,
        "message": f"Código '{code}' não encontrado nesta rota."
    }
    
    return {"success": True, "updated_at": now_str, "status": req.status}

@app.post("/api/driver/gps_ping")
async def api_driver_gps(req: GpsPingRequest, session: dict = Depends(require_driver_session)):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE drivers 
        SET last_lat = ?, last_lng = ?, last_gps_time = ?
        WHERE id = ?
    """, (req.lat, req.lng, now_str, req.driver_id))
    conn.commit()
    conn.close()
    return {"success": True, "timestamp": now_str}

@app.get("/api/manager/dashboard")
async def api_manager_dashboard(session: dict = Depends(require_manager_session)):
    conn = get_db()
    cursor = conn.cursor()
    
    # Overview
    cursor.execute("""
        SELECT 
            COUNT(id) as total_stops,
            SUM(CASE WHEN status = 'Entregue' THEN 1 ELSE 0 END) as entregues,
            SUM(CASE WHEN status = 'Não Entregue' THEN 1 ELSE 0 END) as falhadas,
            SUM(CASE WHEN status = 'Pendente' THEN 1 ELSE 0 END) as pendentes
        FROM route_stops
    """)
    totals = dict(cursor.fetchone())
    
    # Routes breakdown
    cursor.execute("""
        SELECT 
            rs.route_id,
            COUNT(rs.id) as total,
            SUM(CASE WHEN rs.status = 'Entregue' THEN 1 ELSE 0 END) as entregues,
            SUM(CASE WHEN rs.status = 'Não Entregue' THEN 1 ELSE 0 END) as falhadas,
            SUM(CASE WHEN rs.status = 'Pendente' THEN 1 ELSE 0 END) as pendentes,
            d.id as driver_id,
            d.name as driver_name,
            d.vehicle,
            d.last_lat,
            d.last_lng,
            d.last_gps_time
        FROM route_stops rs
        LEFT JOIN drivers d ON d.assigned_route_id = rs.route_id
        GROUP BY rs.route_id
        ORDER BY rs.route_id
    """)
    routes = [dict(row) for row in cursor.fetchall()]
    
    # All drivers
    cursor.execute("SELECT * FROM drivers ORDER BY name ASC")
    drivers = [dict(row) for row in cursor.fetchall()]
    
    # Available routes list
    cursor.execute("SELECT DISTINCT route_id FROM route_stops ORDER BY route_id")
    available_routes = [r["route_id"] for r in cursor.fetchall()]
    
    # Activity log (recent 40 items)
    cursor.execute("SELECT * FROM activity_log ORDER BY id DESC LIMIT 40")
    activity = [dict(row) for row in cursor.fetchall()]
    
    # Failure reasons
    cursor.execute("SELECT * FROM failure_reasons ORDER BY id ASC")
    reasons = [dict(row) for row in cursor.fetchall()]
    
    conn.close()
    
    return {
        "totals": totals,
        "routes": routes,
        "drivers": drivers,
        "available_routes": available_routes,
        "activity": activity,
        "reasons": reasons
    }

@app.get("/api/manager/route_details/{route_id}")
async def api_manager_route_details(route_id: str, session: dict = Depends(require_manager_session)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM route_stops 
        WHERE route_id = ? 
        ORDER BY sequence ASC, id ASC
    """, (route_id,))
    stops = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"route_id": route_id, "stops": stops}

@app.post("/api/manager/assign")
async def api_manager_assign(req: AssignDriverRequest, session: dict = Depends(require_manager_session)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE drivers SET assigned_route_id = ? WHERE id = ?", (req.route_id, req.driver_id))
    conn.commit()
    conn.close()
    return {"success": True}

@app.get("/api/reasons")
async def api_get_reasons():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM failure_reasons ORDER BY id ASC")
    reasons = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return {"reasons": reasons}

@app.post("/api/reasons")
async def api_add_reason(req: AddReasonRequest):
    reason_str = req.reason.strip()
    if not reason_str:
        raise HTTPException(status_code=400, detail="Motivo inválido")
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO failure_reasons (reason) VALUES (?)", (reason_str,))
    conn.commit()
    conn.close()
    return {"success": True}

@app.get("/api/template")
async def api_download_template():
    template_path = os.path.join(DATA_DIR, "AppGeoRoutePlan_Template.xlsx")
    if not os.path.exists(template_path):
        build_app_georouteplan_template(template_path)
    return FileResponse(
        template_path,
        filename="AppGeoRoutePlan.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

@app.get("/api/export")
async def api_export_excel(session: dict = Depends(require_manager_session)):
    now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    export_filename = f"Relatorio_Distribuicao_{now_str}.xlsx"
    export_path = os.path.join(EXPORTS_DIR, export_filename)
    
    try:
        generate_export_excel(export_path)
        return FileResponse(
            export_path,
            filename=export_filename,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao gerar Excel: {str(e)}")

@app.post("/api/clear")
async def api_clear_session(session: dict = Depends(require_manager_session)):
    clear_session_db()
    set_session_meta("session_active", "0")
    return {"success": True, "message": "Sessão do dia limpa com sucesso!"}
