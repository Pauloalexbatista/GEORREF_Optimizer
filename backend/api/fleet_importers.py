"""Importadores especializados de Mobiliário, Alimentar e Frota."""
import io
import json
import os
import re
import sys
import unicodedata
from typing import Any, Dict, List, Optional
import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from database import ensure_entregas_columns, get_db, get_projeto, save_frota_projeto
from utils.geocoder_engine import WaterfallGeocoder
from utils.persistence_manager import deserialize_state, serialize_state
from backend.api.auth import UserResponse, get_current_user
from backend.api.fleet_schemas import _clean_coord, _match_col, _norm_col, _pick_first_valid, find_matching_warehouse_name

DB_GEO_PATH = os.getenv("DB_GEO_PATH", "geocoding.db")
router = APIRouter()


def _extract_tabular_lines(filename: str, raw_bytes: bytes) -> List[str]:
    """Lê ficheiros de texto tabulado (.txt/.csv/.tsv) ou converte folhas Excel simples (.xlsx/.xls),
    rejeitando ficheiros binários Excel completos de 9 abas com mensagem clara."""
    fn_low = (filename or "").lower()
    is_zip_xlsx = raw_bytes[:4] == b"PK\x03\x04"
    is_ole_xls = raw_bytes[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    is_excel = is_zip_xlsx or is_ole_xls or fn_low.endswith((".xlsx", ".xls", ".xlsm"))

    if is_excel:
        try:
            excel_file = pd.ExcelFile(io.BytesIO(raw_bytes))
            sheet_names_low = [s.strip().lower() for s in excel_file.sheet_names]
            canonical_hits = sum(
                1 for s in ["armazéns", "armazens", "frota", "entregas", "rotas", "regras"]
                if s in sheet_names_low
            )
            if canonical_hits >= 2:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"O ficheiro '{filename}' é um Excel completo (9 abas). "
                        "Para o importar, utilize a opção '1. Ficheiro Excel Modelo' (+ Selecionar Excel)."
                    ),
                )
            df = excel_file.parse(sheet_name=0, header=None, dtype=str).fillna("")
            lines = []
            for _, row in df.iterrows():
                vals = [str(v).replace("\r", " ").replace("\n", " ").strip() for v in row.tolist()]
                if any(vals):
                    lines.append("\t".join(vals))
            return lines
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail=f"Não foi possível ler o ficheiro Excel '{filename}': {exc}",
            )

    text = None
    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
        try:
            text = raw_bytes.decode(enc)
            break
        except Exception:
            continue
    if text is None:
        text = raw_bytes.decode("utf-8", errors="ignore")
    return [l.strip("\r\n") for l in text.split("\n") if l.strip()]


def _strip_accents_lower(val: str) -> str:
    nfkd = unicodedata.normalize("NFKD", str(val or ""))
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()


def _detect_alimentar_pedidos_format(raw_lines: List[str]) -> str:
    """Identifica o formato de pedidos Alimentar pelo cabeçalho:
    - 'eci_cliente': Excel direto do El Corte Inglés (Centro, Fecha Reparto, Tramo, Envío, Pedido...)
    - 'auchan_017': Excel direto da Auchan (017_*.xlsx: Loja, ID Encomenda, Início do slot de entrega, CP7...)
    - 'pedidos_interno': Formato tabular padrão (_pedidos.txt).
    """
    if not raw_lines:
        return "pedidos_interno"
    cols = {_strip_accents_lower(c) for c in raw_lines[0].split("\t")}
    if "centro" in cols and "tramo" in cols and ("codigo postal" in cols or "direccion" in cols):
        return "eci_cliente"
    if "id encomenda" in cols and "cp7" in cols and any("slot de entrega" in c for c in cols):
        return "auchan_017"
    return "pedidos_interno"


def _normalize_cp_pt(raw_cp: str) -> str:
    s = re.sub(r"\s+", "", str(raw_cp or "").strip())
    if re.fullmatch(r"\d{7}", s):
        return f"{s[:4]}-{s[4:]}"
    return s


def _normalize_hhmm(raw_val: str, default: str) -> str:
    s = str(raw_val or "").strip()
    if not s:
        return default
    m = re.search(r"(\d{1,2}):(\d{2})", s)
    if m:
        return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}"
    if re.fullmatch(r"\d{4}", s):
        return f"{s[:2]}:{s[2:]}"
    return default


def _normalize_date_str(raw_val: str) -> str:
    s = str(raw_val or "").strip()
    if not s:
        return ""
    if re.fullmatch(r"\d{8}", s):
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    if "/" in s:
        p = s.split(" ")[0].split("/")
        if len(p) == 3:
            return f"{p[2]}-{p[1]}-{p[0]}" if len(p[2]) == 4 else f"{p[0]}-{p[1]}-{p[2]}"
    if "-" in s:
        p = s.split(" ")[0].split("-")
        if len(p) == 3 and len(p[2]) == 4:
            return f"{p[2]}-{p[1]}-{p[0]}"
        return s.split(" ")[0]
    return s

@router.post("/import-mobiliario/{project_id}")
async def import_mobiliario_files(
    project_id: int,
    files: List[UploadFile] = File(...),
    current_user: UserResponse = Depends(get_current_user)
):
    """
    Importa ficheiros Mobiliário do sistema ERP da empresa (Stores, Fleet, Services)
    e popula diretamente as tabelas SQLite (entregas, frota) e o snapshot GeoRoutePlan.
    """
    proj = get_projeto(project_id)
    if not proj or (proj["empresa_id"] != current_user.empresa_id and not getattr(current_user, "is_superadmin", False)):
        raise HTTPException(status_code=403, detail="Não tem permissão para aceder a este projeto.")

    if not files:
        raise HTTPException(status_code=400, detail="Nenhum ficheiro fornecido para importação.")

    try:
        from datetime import datetime
        from core.session_state import FleetVehicle
        from database import save_frota_projeto

        google_api_key = current_user.google_api_key if hasattr(current_user, 'google_api_key') else None
        if not google_api_key:
            from database import get_google_api_key
            google_api_key = get_google_api_key()

        db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), DB_GEO_PATH)
        geocoder = WaterfallGeocoder(db_path, google_api_key=google_api_key)

        def _decode_file(raw_bytes: bytes) -> str:
            for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
                try:
                    return raw_bytes.decode(enc)
                except Exception:
                    continue
            return raw_bytes.decode("utf-8", errors="ignore")

        def _parse_time_min(val_str: str) -> int:
            if not val_str:
                return 15
            s = str(val_str).strip()
            if ":" in s:
                parts = s.split(":")
                try:
                    h = int(parts[0])
                    m = int(parts[1])
                    return h * 60 + m
                except Exception:
                    pass
            try:
                return int(float(s))
            except Exception:
                return 15

        def _parse_flt(val_str, default=0.0) -> float:
            if val_str is None:
                return default
            s = str(val_str).strip().replace(",", ".")
            try:
                return float(s)
            except Exception:
                return default

        # Ler e categorizar os ficheiros
        file_stores_lines = []
        file_fleet_lines = []
        file_services_lines = []

        for f in files:
            content_bytes = await f.read()
            raw_lines = _extract_tabular_lines(f.filename or "", content_bytes)
            if not raw_lines:
                continue

            first_cols = raw_lines[0].split("\t")
            fn = f.filename.lower() if f.filename else ""
            num_cols = len(first_cols)

            if "store" in fn or "armaz" in fn or num_cols == 13 or (num_cols >= 10 and num_cols <= 15):
                file_stores_lines = raw_lines
            elif "fleet" in fn or "frota" in fn or num_cols == 41 or (num_cols >= 35 and num_cols <= 43):
                file_fleet_lines = raw_lines
            elif "service" in fn or "servi" in fn or "entrega" in fn or num_cols == 47 or num_cols >= 44:
                file_services_lines = raw_lines

        if not file_stores_lines and not file_fleet_lines and not file_services_lines:
            raise HTTPException(
                status_code=400,
                detail="Não foi possível identificar os ficheiros Mobiliário (Stores, Fleet ou Services). Verifique se enviou os ficheiros de texto tabulados correspondentes."
            )

        # 1. Processar Armazéns (Stores)
        wh_rows = []
        store_map = {}  # store_id -> wh_row
        for line in file_stores_lines:
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            w_name = parts[0].strip()
            w_id = parts[1].strip()
            w_addr = parts[2].strip() if len(parts) > 2 else ""
            w_cp = parts[4].strip() if len(parts) > 4 else ""
            w_loc = parts[5].strip() if len(parts) > 5 else ""
            w_lon = _parse_flt(parts[7]) if len(parts) > 7 else 0.0
            w_lat = _parse_flt(parts[8]) if len(parts) > 8 else 0.0
            w_load = _parse_time_min(parts[11]) if len(parts) > 11 else 30

            if (w_lat == 0.0 or w_lon == 0.0) and (w_addr or w_cp):
                try:
                    res_tuple = geocoder.resolve_address(w_addr, w_cp, w_loc, fast_mode=True)
                    res = res_tuple[0] if isinstance(res_tuple, tuple) else res_tuple
                    if res and res.get("lat") and res.get("lon"):
                        w_lat = float(res["lat"])
                        w_lon = float(res["lon"])
                except Exception:
                    pass

            wh_item = {
                "Nome_Armazem": w_name,
                "Nome": w_name,
                "Store_ID": w_id,
                "Morada": w_addr,
                "CP": w_cp,
                "Codigo_Postal": w_cp,
                "Localidade": w_loc,
                "Latitude": w_lat,
                "Longitude": w_lon,
                "Hora_Abertura": "06:00:00",
                "Hora_Fecho": "22:00:00",
                "Tempo_Carga_Min": w_load,
                "Contacto_Responsavel": ""
            }
            wh_rows.append(wh_item)
            if w_id:
                store_map[w_id] = wh_item

        # Fallback de Armazém se Stores não foi fornecido
        if not wh_rows:
            wh_rows.append({
                "Nome_Armazem": "Armazém Principal",
                "Nome": "Armazém Principal",
                "Store_ID": "19",
                "Morada": "Zona Industrial de Frielas",
                "CP": "2660-026",
                "Codigo_Postal": "2660-026",
                "Localidade": "Frielas",
                "Latitude": 38.818668,
                "Longitude": -9.148433,
                "Hora_Abertura": "06:00:00",
                "Hora_Fecho": "22:00:00",
                "Tempo_Carga_Min": 30,
                "Contacto_Responsavel": ""
            })
            store_map["19"] = wh_rows[0]

        # 2. Processar Frota (Fleet)
        fleet_dict = {}
        veh_code_to_name = {}
        veh_to_id = {}
        driver_to_id = {}
        drivers_list = []
        fleet_rows_for_db = []

        for line in file_fleet_lines:
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            v_id = parts[0].strip()
            v_name = parts[1].strip() or f"Viatura {v_id}"
            d_id = parts[2].strip() if len(parts) > 2 else ""
            d_name = parts[3].strip() if len(parts) > 3 else ""
            v_store_id = parts[4].strip() if len(parts) > 4 else ""
            v_rules = parts[6].strip() if len(parts) > 6 else ""
            v_kg = _parse_flt(parts[11], 1000.0) if len(parts) > 11 else 1000.0
            raw_vol = _parse_flt(parts[13], 10.0) if len(parts) > 13 else 10.0
            v_vol = round(raw_vol / 1000.0, 2) if raw_vol > 50 else raw_vol
            v_max = int(_parse_flt(parts[15], 30)) if len(parts) > 15 else 30
            v_start = parts[19].strip() if len(parts) > 19 and parts[19].strip() else "08:00"
            v_end = parts[20].strip() if len(parts) > 20 and parts[20].strip() else "20:00"
            v_max_trips = int(_parse_flt(parts[39], 1)) if len(parts) > 39 else 1
            v_segunda_volta = "Sim" if v_max_trips >= 2 else "Não"

            wh_name = store_map.get(v_store_id, {}).get("Nome_Armazem", wh_rows[0]["Nome_Armazem"])

            v_obj = FleetVehicle(
                capacidade_kg=v_kg,
                capacidade_vol=v_vol,
                custo_km=0.0,
                velocidade_media=50.0,
                horario_inicio=v_start,
                horario_fim=v_end,
                armazem=wh_name
            )
            v_obj.custo_hora = 0.0
            v_obj.max_entregas = v_max
            v_obj.regras = v_rules
            v_obj.motorista_nome = d_name
            v_obj.codigo_veiculo = v_id
            v_obj.codigo_motorista = d_id
            v_obj.segunda_volta = v_segunda_volta
            fleet_dict[v_name] = v_obj

            veh_code_to_name[v_id] = v_name
            veh_to_id[v_name] = v_id
            if d_name:
                driver_to_id[d_name] = d_id
                driver_to_id[v_name] = d_id

            fleet_rows_for_db.append({
                "veiculo": v_name,
                "capacidade_kg": v_kg,
                "capacidade_volume": v_vol,
                "custo_km": 0.0,
                "velocidade_media": 50.0,
                "horario_inicio": v_start,
                "horario_fim": v_end,
                "armazem": wh_name,
                "regras": v_rules,
                "max_entregas": v_max,
                "motorista_nome": d_name,
                "motorista_telemovel": "910000000",
                "codigo_veiculo": v_id,
                "codigo_motorista": d_id,
                "is_active": 1,
                "segunda_volta": v_segunda_volta
            })

            if d_name:
                drivers_list.append({
                    "name": d_name,
                    "pin": "1234",
                    "phone": "910000000",
                    "vehicle": v_name,
                    "matricula": "",
                    "route": v_name,
                    "is_active": 1
                })

        # 3. Processar Serviços / Entregas (Services)
        deliveries_list = []
        routes_solution_list = []
        detected_service_date = ""

        for s_idx, line in enumerate(file_services_lines):
            parts = line.split("\t")
            if len(parts) < 8:
                continue

            s_rules = parts[2].strip() if len(parts) > 2 else ""
            
            # Verificar se é Entrega (Colunas Q a AC) ou Levantamento (Colunas D a P)
            doc_id = parts[16].strip() if len(parts) > 16 else ""
            is_pickup = False

            if doc_id:
                # Entrega
                cli_name = parts[17].strip() if len(parts) > 17 and parts[17].strip() else doc_id
                addr = parts[18].strip() if len(parts) > 18 else ""
                cp = parts[19].strip() if len(parts) > 19 else ""
                loc = parts[20].strip() if len(parts) > 20 else ""
                lon_in = parts[22].strip() if len(parts) > 22 else ""  # Coluna W = Longitude (-)
                lat_in = parts[23].strip() if len(parts) > 23 else ""  # Coluna X = Latitude (+)
                j1_start = parts[24].strip() if len(parts) > 24 and parts[24].strip() else "08:00"
                j1_end = parts[25].strip() if len(parts) > 25 and parts[25].strip() else "20:00"
                unload_min = _parse_time_min(parts[26]) if len(parts) > 26 else 15
                op_type = "D"
            elif len(parts) > 3 and parts[3].strip():
                # Levantamento (Pickup no cliente/fornecedor para trazer ao armazém)
                doc_id = parts[3].strip()
                cli_name = parts[4].strip() if len(parts) > 4 and parts[4].strip() else doc_id
                addr = parts[5].strip() if len(parts) > 5 else ""
                cp = parts[6].strip() if len(parts) > 6 else ""
                loc = parts[7].strip() if len(parts) > 7 else ""
                lon_in = parts[9].strip() if len(parts) > 9 else ""   # Coluna J = Longitude (-)
                lat_in = parts[10].strip() if len(parts) > 10 else "" # Coluna K = Latitude (+)
                j1_start = parts[11].strip() if len(parts) > 11 and parts[11].strip() else "08:00"
                j1_end = parts[12].strip() if len(parts) > 12 and parts[12].strip() else "20:00"
                unload_min = _parse_time_min(parts[13]) if len(parts) > 13 else 10
                op_type = "P"
                is_pickup = True
            else:
                continue

            weight = _parse_flt(parts[30]) if len(parts) > 30 else 50.0
            raw_vol = _parse_flt(parts[31]) if len(parts) > 31 else 10.0
            volume = round(raw_vol / 1000.0, 3) if raw_vol > 0 else 0.01

            v_code = parts[33].strip() if len(parts) > 33 else ""
            drv_code = parts[34].strip() if len(parts) > 34 else ""
            s_store_id = parts[35].strip() if len(parts) > 35 else ""
            stop_order = int(_parse_flt(parts[36], s_idx + 1)) if len(parts) > 36 else (s_idx + 1)
            raw_date = parts[41].strip() if len(parts) > 41 else ""
            if raw_date and not detected_service_date:
                detected_service_date = raw_date

            wh_name = store_map.get(s_store_id, {}).get("Nome_Armazem", wh_rows[0]["Nome_Armazem"])

            # Georreferenciação: verificar se já vem preenchido no ficheiro
            lat, lon = 0.0, 0.0
            if lon_in and lat_in:
                try:
                    clon = float(lon_in.replace(",", "."))
                    clat = float(lat_in.replace(",", "."))
                    if clon != 0.0 and clat != 0.0:
                        # Se vierem trocadas (positivo em Lon e negativo em Lat):
                        if clon > 0 and clat < 0:
                            clon, clat = clat, clon
                        lon = clon
                        lat = clat
                except Exception:
                    pass

            # Caso não venha no ficheiro, recorre à cascata Low-Cost
            if lat == 0.0 and lon == 0.0 and (addr or cp):
                try:
                    res_tuple = geocoder.resolve_address(addr, cp, loc, fast_mode=True)
                    res_geo = res_tuple[0] if isinstance(res_tuple, tuple) else res_tuple
                    if res_geo and res_geo.get("lat") and res_geo.get("lon"):
                        lat = float(res_geo["lat"])
                        lon = float(res_geo["lon"])
                except Exception:
                    pass

            qual = 1 if (lat != 0.0 and lon != 0.0) else 99
            src = "OSM/LOCAL" if qual == 1 else "PENDENTE"

            # Nome da viatura associada
            assigned_veh_name = "Por Distribuir"
            if v_code:
                if v_code in veh_code_to_name:
                    assigned_veh_name = veh_code_to_name[v_code]
                elif v_code in fleet_dict:
                    assigned_veh_name = v_code
                else:
                    assigned_veh_name = f"Viatura {v_code}"
                    veh_code_to_name[v_code] = assigned_veh_name
                    veh_to_id[assigned_veh_name] = v_code
                    if drv_code:
                        driver_to_id[assigned_veh_name] = drv_code

            d_entry = {
                "Armazem": wh_name,
                "Doc_ID": doc_id,
                "Codigo_Cliente": doc_id,
                "Cliente": cli_name,
                "Nome_Cliente": cli_name,
                "Morada": addr,
                "CP": cp,
                "Codigo_Postal": cp,
                "Localidade": loc,
                "Latitude": lat,
                "Longitude": lon,
                "Telefone_Cliente": "",
                "Telefone": "",
                "Peso_KG": weight,
                "Peso": weight,
                "Volume_M3": volume,
                "Volume_m3": volume,
                "Cx_Ambiente": 0,
                "Cx_Frio": 0,
                "Cx_Congelado": 0,
                "Total_Cx": 0,
                "cx_ambiente": 0,
                "cx_frio": 0,
                "cx_congelado": 0,
                "total_cx": 0,
                "Janela_Inicio": j1_start,
                "Janela_Fim": j1_end,
                "Janela_Horaria": f"{j1_start} - {j1_end}",
                "Tempo_Descarga_Min": unload_min,
                "Tipo_Operacao": op_type,
                "Regras": s_rules,
                "Notas_Motorista": "",
                "Observacoes": "",
                "Prioridade": "Normal",
                "Vendedor": "",
                "Rota": assigned_veh_name,
                "Ordem": stop_order,
                "Ordem_Paragem": stop_order
            }
            deliveries_list.append(d_entry)

            if assigned_veh_name != "Por Distribuir":
                routes_solution_list.append({
                    "id": len(routes_solution_list) + 1,
                    "ID_Original": doc_id,
                    "Doc_ID": doc_id,
                    "Codigo_Cliente": doc_id,
                    "Cliente": cli_name,
                    "Nome_Cliente": cli_name,
                    "Morada": addr,
                    "CP": cp,
                    "Localidade": loc,
                    "Telefone_Cliente": "",
                    "Telefone": "",
                    "Latitude": lat,
                    "Longitude": lon,
                    "Rota": assigned_veh_name,
                    "Veiculo": assigned_veh_name,
                    "Armazem": wh_name,
                    "Ordem": stop_order,
                    "Ordem_Paragem": stop_order,
                    "Janela_Horaria": f"{j1_start} - {j1_end}",
                    "Hora_Chegada_Prevista": "",
                    "Hora_Saida_Prevista": "",
                    "Distancia_KM": 0.0,
                    "Distancia_Acumulada_KM": 0.0,
                    "Tempo_Viagem_Min": 0.0,
                    "Tempo_Espera_Min": 0.0,
                    "Carga_Restante_KG": weight,
                    "Carga_Restante_Vol": volume,
                    "Status": "Planeado",
                    "Notas_Motorista": "",
                    "Observacoes": "",
                    "Vendedor": "",
                    "Peso_KG": weight,
                    "Volume_m3": volume,
                    "Tipo_Operacao": op_type
                })

        # 4. Guardar Entregas na tabela SQLite entregas
        if deliveries_list:
            ensure_entregas_columns()
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM entregas WHERE projeto_id = ?", (project_id,))
                for d in deliveries_list:
                    lat_d = float(d.get("Latitude", 0.0))
                    lon_d = float(d.get("Longitude", 0.0))
                    qual_d = 1 if (lat_d != 0 and lon_d != 0) else 99
                    src_d = "FICHEIRO" if qual_d == 1 else "PENDENTE"
                    cursor.execute("""
                        INSERT INTO entregas (
                            projeto_id, codigo_cliente, nome_cliente, morada, codigo_postal, _concelho,
                            peso_kg, volume_m3, prioridade, janela_inicio, janela_fim, tempo_descarga_min,
                            latitude, longitude, nivel_qualidade, fonte_match, morada_encontrada, armazem,
                            telefone, observacoes, vendedor, rota, ordem_paragem, regras, tipo_operacao
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        project_id, d.get("Doc_ID", ""), d.get("Cliente", ""), d.get("Morada", ""),
                        d.get("CP", ""), d.get("Localidade", ""), float(d.get("Peso_KG", 50.0)),
                        float(d.get("Volume_M3", 0.1)), 2, d.get("Janela_Inicio", "08:00"),
                        d.get("Janela_Fim", "18:00"), int(d.get("Tempo_Descarga_Min", 15)),
                        lat_d, lon_d, qual_d, src_d,
                        d.get("Morada", ""), d.get("Armazem", wh_rows[0]["Nome_Armazem"]),
                        "", "", "", d.get("Rota", "Por Distribuir"),
                        int(d.get("Ordem", 1)), str(d.get("Regras", "") or ""),
                        str(d.get("Tipo_Operacao", "D") or "D")
                    ))
                conn.commit()

        # 5. Guardar Frota na tabela SQLite frota
        if fleet_rows_for_db:
            save_frota_projeto(project_id, fleet_rows_for_db)

        # 6. Salvar Snapshot completo
        df_wh = pd.DataFrame(wh_rows) if wh_rows else pd.DataFrame()
        df_routes_imported = pd.DataFrame(routes_solution_list) if routes_solution_list else pd.DataFrame()
        has_routes = not df_routes_imported.empty

        state_dict = {
            "warehouses_geocoded": df_wh,
            "fleet_config": fleet_dict,
            "rules_matrix": [],
            "clients_geocoded": pd.DataFrame(deliveries_list) if deliveries_list else pd.DataFrame(),
            "routes_solution": df_routes_imported if has_routes else None,
            "routes_df": df_routes_imported if has_routes else None,
            "drivers": drivers_list,
            "motoristas": drivers_list,
            "service_date": detected_service_date or datetime.now().strftime("%Y-%m-%d"),
            "mobiliario_meta": {
                "store_map": {k: {"Nome": v.get("Nome_Armazem"), "ID": k} for k, v in store_map.items()},
                "veh_to_id": veh_to_id,
                "driver_to_id": driver_to_id
            },
            "phase_1_complete": bool(deliveries_list),
            "phase_2_complete": bool(fleet_dict),
            "phase_3_complete": has_routes
        }

        payload = serialize_state(state_dict)
        fase_num = 3 if has_routes else 2
        snapshot_name = f"Importação Mobiliário ({datetime.now().strftime('%H:%M:%S')})"

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO snapshots (projeto_id, utilizador_id, fase_atual, nome_snapshot, payload_json) VALUES (?, ?, ?, ?, ?)",
                (project_id, current_user.id, fase_num, snapshot_name, payload)
            )
            conn.commit()

        return {
            "status": "success",
            "message": f"Ficheiros Mobiliário importados com sucesso! ({len(wh_rows)} armazéns, {len(fleet_dict)} veículos, {len(deliveries_list)} entregas georreferenciadas, {len(routes_solution_list)} serviços atribuídos).",
            "num_warehouses": len(wh_rows),
            "num_vehicles": len(fleet_dict),
            "num_deliveries": len(deliveries_list),
            "num_routes": len(routes_solution_list)
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao importar ficheiros Mobiliário: {str(e)}")


import re
from datetime import datetime

from core.session_state import FleetVehicle
from database import save_frota_projeto

@router.post("/import-alimentar/{project_id}")
async def import_alimentar_files(
    project_id: int,
    files: List[UploadFile] = File(...),
    current_user: UserResponse = Depends(get_current_user)
):
    """
    Importa ficheiros da Distribuição Alimentar (Lojas, Frota e Pedidos)
    e popula diretamente as tabelas SQLite (entregas, frota) e o snapshot GeoRoutePlan.
    """
    proj = get_projeto(project_id)
    if not proj or (proj["empresa_id"] != current_user.empresa_id and not getattr(current_user, "is_superadmin", False)):
        raise HTTPException(status_code=403, detail="Não tem permissão para aceder a este projeto.")

    try:
        google_api_key = os.getenv("GOOGLE_MAPS_API_KEY", "")
        root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        db_path = os.path.join(root_dir, DB_GEO_PATH)
        geocoder = WaterfallGeocoder(db_path, google_api_key=google_api_key)

        def _decode_file(raw_bytes: bytes) -> str:
            for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
                try:
                    return raw_bytes.decode(enc)
                except Exception:
                    continue
            return raw_bytes.decode("utf-8", errors="ignore")

        def _parse_time_min(val_str: Any) -> int:
            if not val_str:
                return 15
            s = str(val_str).strip()
            if ":" in s:
                parts = s.split(":")
                try:
                    return int(parts[0]) * 60 + int(parts[1])
                except Exception:
                    return 15
            try:
                return int(float(s.replace(",", ".")))
            except Exception:
                return 15

        def _parse_flt(val_str: Any, default: float = 0.0) -> float:
            if val_str is None or val_str == "":
                return default
            s = str(val_str).strip().replace(",", ".")
            try:
                return float(s)
            except Exception:
                return default

        # Obter estado anterior do projeto para preservar tabelas que não foram enviadas
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT payload_json FROM snapshots WHERE projeto_id = ? ORDER BY id DESC LIMIT 1", (project_id,))
            snap_row = cursor.fetchone()
        existing_state = deserialize_state(snap_row["payload_json"]) if snap_row and snap_row["payload_json"] else {}

        # Ler e categorizar os ficheiros
        file_lojas_lines = []
        file_fleet_lines = []
        file_pedidos_lines = []
        pedidos_filename = ""
        fleet_filename = ""

        for f in files:
            content_bytes = await f.read()
            raw_lines = _extract_tabular_lines(f.filename or "", content_bytes)
            if not raw_lines:
                continue

            first_cols = raw_lines[0].split("\t")
            fn = f.filename if f.filename else ""
            fn_low = fn.lower()
            num_cols = len(first_cols)
            detected_pedidos_fmt = _detect_alimentar_pedidos_format(raw_lines)

            if detected_pedidos_fmt in ("eci_cliente", "auchan_017"):
                file_pedidos_lines = raw_lines
                pedidos_filename = fn
            elif "loja" in fn_low or "store" in fn_low or "armaz" in fn_low or num_cols == 10 or (num_cols >= 8 and num_cols <= 15 and "nome_armazem" in raw_lines[0].lower()):
                file_lojas_lines = raw_lines
            elif "frota" in fn_low or "fleet" in fn_low or (num_cols >= 30 and num_cols <= 34):
                file_fleet_lines = raw_lines
                fleet_filename = fn
            elif "pedido" in fn_low or "pedidos" in fn_low or "service" in fn_low or "servi" in fn_low or "entrega" in fn_low or (num_cols >= 35 and num_cols <= 42):
                file_pedidos_lines = raw_lines
                pedidos_filename = fn

        if not file_lojas_lines and not file_fleet_lines and not file_pedidos_lines:
            raise HTTPException(
                status_code=400,
                detail="Não foi possível identificar os ficheiros da Distribuição Alimentar (Lojas, Frota ou Pedidos). Verifique se enviou os ficheiros de texto tabulados correspondentes."
            )

        # 1. Processar Lojas (Armazéns)
        wh_rows = []
        store_map = {}
        for idx, line in enumerate(file_lojas_lines):
            if idx == 0 and "nome_armazem" in line.lower():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            w_name = parts[0].strip()
            w_addr = parts[1].strip() if len(parts) > 1 else ""
            w_cp = parts[2].strip() if len(parts) > 2 else ""
            w_loc = parts[3].strip() if len(parts) > 3 else ""
            w_lat = _parse_flt(parts[4]) if len(parts) > 4 else 0.0
            w_lon = _parse_flt(parts[5]) if len(parts) > 5 else 0.0
            w_open = parts[6].strip() if len(parts) > 6 and parts[6].strip() else "06:00:00"
            w_close = parts[7].strip() if len(parts) > 7 and parts[7].strip() else "22:00:00"
            w_load = _parse_time_min(parts[8]) if len(parts) > 8 else 30
            w_cont = parts[9].strip() if len(parts) > 9 else ""

            if (w_lat == 0.0 or w_lon == 0.0) and (w_addr or w_cp):
                try:
                    res_tuple = geocoder.resolve_address(w_addr, w_cp, w_loc, fast_mode=True)
                    res = res_tuple[0] if isinstance(res_tuple, tuple) else res_tuple
                    if res and res.get("lat") and res.get("lon"):
                        w_lat = float(res["lat"])
                        w_lon = float(res["lon"])
                except Exception:
                    pass

            wh_item = {
                "Nome_Armazem": w_name,
                "Nome": w_name,
                "Morada": w_addr,
                "CP": w_cp,
                "Codigo_Postal": w_cp,
                "Localidade": w_loc,
                "Latitude": w_lat,
                "Longitude": w_lon,
                "Hora_Abertura": w_open,
                "Hora_Fecho": w_close,
                "Tempo_Carga_Min": w_load,
                "Contacto_Responsavel": w_cont
            }
            wh_rows.append(wh_item)
            norm_key = re.sub(r'[^a-zA-Z0-9]', '', w_name.lower())
            store_map[norm_key] = wh_item
            store_map[w_name] = wh_item

        if not wh_rows:
            raw_prev_wh = _pick_first_valid(
                existing_state.get("warehouses_geocoded"),
                existing_state.get("warehouses_used"),
                existing_state.get("warehouses")
            )
            if raw_prev_wh is not None:
                df_prev_wh = raw_prev_wh if isinstance(raw_prev_wh, pd.DataFrame) else pd.DataFrame(raw_prev_wh)
                if not df_prev_wh.empty:
                    wh_rows = df_prev_wh.to_dict(orient="records")
                    for w in wh_rows:
                        w_name = str(w.get("Nome_Armazem", w.get("name", ""))).strip()
                        if w_name:
                            norm_k = re.sub(r'[^a-zA-Z0-9]', '', w_name.lower())
                            store_map[norm_k] = w
                            store_map[w_name.lower()] = w
            if not wh_rows:
                wh_rows.append({
                    "Nome_Armazem": "Loja Central",
                    "Nome": "Loja Central",
                    "Morada": "Centro de Distribuição Alimentar",
                    "CP": "2810-500",
                    "Codigo_Postal": "2810-500",
                    "Localidade": "Almada",
                    "Latitude": 38.6598,
                    "Longitude": -9.1747,
                    "Hora_Abertura": "06:00:00",
                    "Hora_Fecho": "22:00:00",
                    "Tempo_Carga_Min": 30,
                    "Contacto_Responsavel": ""
                })

        # 2. Processar Frota
        fleet_dict = {}
        veh_code_to_name = {}
        drivers_list = []
        fleet_rows_for_db = []

        for line in file_fleet_lines:
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            v_id = parts[0].strip()
            v_plate = parts[1].strip() if len(parts) > 1 else ""
            v_name = f"Viatura {v_id} ({v_plate})" if v_plate else f"Viatura {v_id}"
            d_id = parts[2].strip() if len(parts) > 2 else ""
            d_name = parts[3].strip() if len(parts) > 3 else ""
            v_store_key = parts[4].strip() if len(parts) > 4 else ""
            v_rules = parts[5].strip() if len(parts) > 5 else ""
            v_start = parts[15].strip() if len(parts) > 15 and parts[15].strip() else "08:00:00"
            v_end = parts[16].strip() if len(parts) > 16 and parts[16].strip() else "20:00:00"
            cap_amb = int(_parse_flt(parts[29])) if len(parts) > 29 and parts[29].strip() else 0
            cap_frio = int(_parse_flt(parts[30])) if len(parts) > 30 and parts[30].strip() else 0
            cap_cong = int(_parse_flt(parts[31])) if len(parts) > 31 and parts[31].strip() else 0

            raw_cap10 = _parse_flt(parts[10], 0.0) if len(parts) > 10 else 0.0
            cap_total_cx = int(raw_cap10) if raw_cap10 > 0 else max(cap_amb, cap_frio, cap_cong, 100)
            if cap_amb == 0 and cap_frio == 0 and cap_cong == 0 and cap_total_cx > 0:
                cap_amb = cap_total_cx
                cap_frio = cap_total_cx
                cap_cong = cap_total_cx

            v_kg = 0.0
            v_vol = 0.0

            target_wh = (
                find_matching_warehouse_name([v_store_key, v_rules, fleet_filename], wh_rows) or
                (wh_rows[0]["Nome_Armazem"] if wh_rows else "Armazém Principal")
            )

            v_obj = FleetVehicle(
                capacidade_kg=v_kg,
                capacidade_vol=v_vol,
                custo_km=0.0,
                velocidade_media=50.0,
                horario_inicio=v_start[:5],
                horario_fim=v_end[:5],
                armazem=target_wh
            )
            v_obj.custo_hora = 0.0
            v_obj.max_entregas = 30
            v_obj.regras = v_rules
            v_obj.motorista_nome = d_name
            v_obj.codigo_veiculo = v_id
            v_obj.codigo_motorista = d_id
            v_obj.segunda_volta = "Não"
            v_obj.cap_cx_ambiente = cap_amb
            v_obj.cap_cx_frio = cap_frio
            v_obj.cap_cx_congelado = cap_cong
            v_obj.cap_cx_total = cap_total_cx

            fleet_dict[v_name] = v_obj
            veh_code_to_name[v_id] = v_name

            fleet_rows_for_db.append({
                "veiculo": v_name,
                "capacidade_kg": v_kg,
                "capacidade_volume": v_vol,
                "custo_km": 0.0,
                "velocidade_media": 50.0,
                "horario_inicio": v_start[:5],
                "horario_fim": v_end[:5],
                "armazem": target_wh,
                "regras": v_rules,
                "max_entregas": 30,
                "motorista_nome": d_name,
                "motorista_telemovel": "910000000",
                "codigo_veiculo": v_id,
                "codigo_motorista": d_id,
                "is_active": 1,
                "segunda_volta": "Não",
                "cap_cx_ambiente": cap_amb,
                "cap_cx_frio": cap_frio,
                "cap_cx_congelado": cap_cong,
                "cap_cx_total": cap_total_cx
            })

            if d_name:
                drivers_list.append({
                    "name": d_name,
                    "pin": "1234",
                    "phone": "910000000",
                    "vehicle": v_name,
                    "matricula": v_plate,
                    "route": v_name,
                    "is_active": 1
                })

        # 3. Processar Pedidos
        deliveries_list = []
        detected_service_date = ""

        # Determinar armazém padrão para os pedidos (baseado no nome do ficheiro, frota importada ou existente)
        default_pedidos_wh = (
            find_matching_warehouse_name([pedidos_filename, fleet_filename], wh_rows) or
            (wh_rows[0]["Nome_Armazem"] if wh_rows else "Armazém Principal")
        )
        if fleet_rows_for_db:
            active_f_whs = {f["armazem"] for f in fleet_rows_for_db if f.get("armazem")}
            if len(active_f_whs) == 1:
                default_pedidos_wh = list(active_f_whs)[0]

        pedidos_fmt = _detect_alimentar_pedidos_format(file_pedidos_lines)
        col_map: Dict[str, int] = {}
        data_lines = file_pedidos_lines
        if pedidos_fmt in ("eci_cliente", "auchan_017") and file_pedidos_lines:
            col_map = {_strip_accents_lower(c): i for i, c in enumerate(file_pedidos_lines[0].split("\t"))}
            data_lines = file_pedidos_lines[1:]

        def _col(parts: List[str], *names: str) -> str:
            for name in names:
                idx = col_map.get(name)
                if idx is not None and idx < len(parts):
                    return parts[idx].strip()
            return ""

        for s_idx, line in enumerate(data_lines):
            parts = line.split("\t")
            phone = ""
            notes = ""
            wh_hints: List[str] = []
            lat, lon = 0.0, 0.0

            if pedidos_fmt == "eci_cliente":
                if len(parts) < 10:
                    continue
                raw_date = _col(parts, "fecha reparto")
                centro = _col(parts, "centro")
                tramo = _col(parts, "tramo")
                t_parts = tramo.split("-") if "-" in tramo else []
                j1_start = _normalize_hhmm(t_parts[0], "08:00") if len(t_parts) >= 1 else "08:00"
                j1_end = _normalize_hhmm(t_parts[1], "20:00") if len(t_parts) >= 2 else "20:00"
                doc_id = _col(parts, "pedido") or _col(parts, "envio") or f"ECI-{s_idx + 1}"
                nome = _col(parts, "nome")
                apelido = _col(parts, "apelido")
                cli_name = f"{nome} {apelido}".strip() or doc_id
                addr = re.sub(r"\s+", " ", _col(parts, "direccion")).strip()
                cp = _normalize_cp_pt(_col(parts, "codigo postal"))
                loc = _col(parts, "localidad") or _col(parts, "concelho")
                phone = re.sub(r"\s+", "", _col(parts, "tlm"))
                cx_frio = int(_parse_flt(_col(parts, "b.frio")))
                cx_cong = int(_parse_flt(_col(parts, "b.congelado")))
                cx_amb = (
                    int(_parse_flt(_col(parts, "b.otro")))
                    + int(_parse_flt(_col(parts, "b.origenes")))
                    + int(_parse_flt(_col(parts, "b.normales")))
                )
                b_totales = int(_parse_flt(_col(parts, "b.totales")))
                if cx_amb == 0 and b_totales > (cx_frio + cx_cong):
                    cx_amb = b_totales - cx_frio - cx_cong
                total_cx = b_totales if b_totales > 0 else (cx_amb + cx_frio + cx_cong)
                unload_min = 15
                s_rules = ""
                if centro == "140":
                    wh_hints.extend(["lisboa", "lx", "140"])
                elif centro == "142":
                    wh_hints.extend(["porto", "gaia", "142"])
                wh_hints.extend([centro, _col(parts, "distrito"), pedidos_filename])

            elif pedidos_fmt == "auchan_017":
                if len(parts) < 15:
                    continue
                loja = _col(parts, "loja")
                raw_date = _col(parts, "data da entrega da encomenda")
                doc_id = _col(parts, "id encomenda") or f"AUC-{s_idx + 1}"
                cli_name = _col(parts, "nome do cliente") or doc_id
                addr = re.sub(r"\s+", " ", _col(parts, "morada de entrega/descarga")).strip()
                cp = _normalize_cp_pt(_col(parts, "cp7"))
                loc = _col(parts, "localidade")
                phone = re.sub(r"\s+", "", _col(parts, "telemovel do cliente"))
                j1_start = _normalize_hhmm(_col(parts, "inicio do slot de entrega"), "08:00")
                j1_end = _normalize_hhmm(_col(parts, "fim do slot de entrega"), "20:00")
                cx_amb = int(_parse_flt(_col(parts, "volumes por ambiente (ambiente)")))
                cx_frio = int(_parse_flt(_col(parts, "volumes por ambiente (refrigerado)")))
                cx_cong = int(_parse_flt(_col(parts, "volumes por ambiente (congelado)")))
                total_cx = cx_amb + cx_frio + cx_cong
                unload_min = 15
                s_rules = _col(parts, "area de entrega")
                ref_pts = _col(parts, "pontos de referencia")
                obs = _col(parts, "comentarios/observacoes")
                notes = " | ".join([x for x in [ref_pts, obs] if x])
                gps_raw = _col(parts, "coordenadas gps")
                if gps_raw and "," in gps_raw:
                    try:
                        g_lat, g_lon = gps_raw.split(",", 1)
                        lat = float(g_lat.strip().replace(",", "."))
                        lon = float(g_lon.strip().replace(",", "."))
                    except Exception:
                        lat, lon = 0.0, 0.0
                wh_hints.extend([loja, s_rules, loc, pedidos_filename])

            else:
                if len(parts) < 25:
                    continue
                raw_date = parts[1].strip() if len(parts) > 1 else ""
                s_rules = parts[6].strip() if len(parts) > 6 else ""
                doc_id = parts[32].strip() if len(parts) > 32 and parts[32].strip() else parts[0].strip()
                cli_name = parts[21].strip() if len(parts) > 21 and parts[21].strip() else doc_id
                addr = parts[22].strip() if len(parts) > 22 else ""
                cp = parts[23].strip() if len(parts) > 23 else ""
                loc = parts[24].strip() if len(parts) > 24 else ""
                lon_str = parts[26].strip() if len(parts) > 26 else ""
                lat_str = parts[27].strip() if len(parts) > 27 else ""
                j1_start = parts[28].strip() if len(parts) > 28 and parts[28].strip() else "08:00"
                j1_end = parts[29].strip() if len(parts) > 29 and parts[29].strip() else "20:00"
                unload_min = _parse_time_min(parts[30]) if len(parts) > 30 else 15
                cx_amb = int(_parse_flt(parts[3])) if len(parts) > 3 and parts[3].strip() else 0
                cx_frio = int(_parse_flt(parts[4])) if len(parts) > 4 and parts[4].strip() else 0
                cx_cong = int(_parse_flt(parts[5])) if len(parts) > 5 and parts[5].strip() else 0
                total_cx = cx_amb + cx_frio + cx_cong
                if lat_str and lon_str:
                    try:
                        lat = float(lat_str.replace(",", "."))
                        lon = float(lon_str.replace(",", "."))
                    except Exception:
                        pass
                wh_hints.extend([s_rules, loc, pedidos_filename])

            if raw_date and not detected_service_date:
                detected_service_date = _normalize_date_str(raw_date)

            weight = 0.0
            volume = 0.0

            if lat == 0.0 and lon == 0.0 and (addr or cp):
                try:
                    res_tuple = geocoder.resolve_address(addr, cp, loc, fast_mode=True)
                    res = res_tuple[0] if isinstance(res_tuple, tuple) else res_tuple
                    if res and res.get("lat") and res.get("lon"):
                        lat = float(res["lat"])
                        lon = float(res["lon"])
                except Exception:
                    pass

            qual = 1 if (lat != 0.0 and lon != 0.0) else 99
            matched_wh = find_matching_warehouse_name([h for h in wh_hints if h], wh_rows)
            wh_name = matched_wh if matched_wh else default_pedidos_wh

            d_entry = {
                "Armazem": wh_name,
                "Doc_ID": doc_id,
                "Codigo_Cliente": doc_id,
                "Cliente": cli_name,
                "Nome_Cliente": cli_name,
                "Morada": addr,
                "CP": cp,
                "Codigo_Postal": cp,
                "Localidade": loc,
                "Latitude": lat,
                "Longitude": lon,
                "Telefone_Cliente": phone,
                "Telefone": phone,
                "Peso_KG": weight,
                "Peso": weight,
                "Volume_M3": volume,
                "Volume_m3": volume,
                "Cx_Ambiente": cx_amb,
                "Cx_Frio": cx_frio,
                "Cx_Congelado": cx_cong,
                "Total_Cx": total_cx,
                "cx_ambiente": cx_amb,
                "cx_frio": cx_frio,
                "cx_congelado": cx_cong,
                "total_cx": total_cx,
                "Janela_Inicio": j1_start,
                "Janela_Fim": j1_end,
                "Janela_Horaria": f"{j1_start} - {j1_end}",
                "Tempo_Descarga_Min": unload_min,
                "Tipo_Operacao": "ENTREGA",
                "Regras": s_rules,
                "Notas_Motorista": notes,
                "Observacoes": notes,
                "Prioridade": "Normal",
                "Vendedor": "",
                "Rota": "Por Distribuir",
                "Ordem": s_idx + 1,
                "Ordem_Paragem": s_idx + 1
            }
            deliveries_list.append(d_entry)

        # 4. Guardar Entregas no SQLite
        if deliveries_list:
            ensure_entregas_columns()
            with get_db() as conn:
                cursor = conn.cursor()
                cursor.execute("DELETE FROM entregas WHERE projeto_id = ?", (project_id,))
                for d in deliveries_list:
                    lat_d = float(d.get("Latitude", 0.0))
                    lon_d = float(d.get("Longitude", 0.0))
                    qual_d = 1 if (lat_d != 0 and lon_d != 0) else 99
                    src_d = "FICHEIRO" if qual_d == 1 else "PENDENTE"
                    cursor.execute("""
                        INSERT INTO entregas (
                            projeto_id, codigo_cliente, nome_cliente, morada, codigo_postal, _concelho,
                            peso_kg, volume_m3, prioridade, janela_inicio, janela_fim, tempo_descarga_min,
                            latitude, longitude, nivel_qualidade, fonte_match, morada_encontrada, armazem,
                            telefone, observacoes, vendedor, rota, ordem_paragem, regras,
                            cx_ambiente, cx_frio, cx_congelado, total_cx
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        project_id, d["Doc_ID"], d["Cliente"], d["Morada"],
                        d["CP"], d["Localidade"], float(d.get("Peso_KG", 0.0)),
                        float(d.get("Volume_M3", 0.0)), 2, d.get("Janela_Inicio", "08:00"),
                        d.get("Janela_Fim", "18:00"), int(d.get("Tempo_Descarga_Min", 15)),
                        lat_d, lon_d, qual_d, src_d, d["Morada"], d["Armazem"],
                        "", "", "", d["Rota"], d["Ordem"], d["Regras"],
                        int(d.get("Cx_Ambiente", 0)), int(d.get("Cx_Frio", 0)), int(d.get("Cx_Congelado", 0)), int(d.get("Total_Cx", 0))
                    ))
                conn.commit()

        # 5. Guardar Frota no SQLite
        if fleet_rows_for_db:
            save_frota_projeto(project_id, fleet_rows_for_db)

        # 6. Salvar Snapshot completo
        df_wh = pd.DataFrame(wh_rows) if wh_rows else pd.DataFrame()

        state_dict = {
            "warehouses_geocoded": df_wh,
            "fleet_config": fleet_dict,
            "rules_matrix": [],
            "clients_geocoded": pd.DataFrame(deliveries_list) if deliveries_list else pd.DataFrame(),
            "routes_solution": None,
            "routes_df": None,
            "drivers": drivers_list,
            "motoristas": drivers_list,
            "service_date": detected_service_date or datetime.now().strftime("%Y-%m-%d"),
            "phase_1_complete": bool(deliveries_list),
            "phase_2_complete": bool(fleet_dict),
            "phase_3_complete": False
        }

        payload = serialize_state(state_dict)
        snapshot_name = f"Importação Alimentar ({datetime.now().strftime('%H:%M:%S')})"

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO snapshots (projeto_id, utilizador_id, fase_atual, nome_snapshot, payload_json) VALUES (?, ?, ?, ?, ?)",
                (project_id, current_user.id, 2, snapshot_name, payload)
            )
            conn.commit()

        return {
            "status": "success",
            "message": f"Ficheiros da Distribuição Alimentar importados com sucesso! ({len(wh_rows)} lojas/armazéns, {len(fleet_dict)} veículos, {len(deliveries_list)} pedidos georreferenciados).",
            "num_warehouses": len(wh_rows),
            "num_vehicles": len(fleet_dict),
            "num_deliveries": len(deliveries_list)
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao importar ficheiros Alimentar: {str(e)}")




@router.post("/import-fleet-file/{project_id}")
async def import_fleet_file_only(
    project_id: int,
    files: List[UploadFile] = File(...),
    current_user: UserResponse = Depends(get_current_user)
):
    """
    Importa exclusivamente ficheiro(s) de Frota (.txt) para o projeto atual,
    associando viaturas e motoristas aos armazéns existentes sem apagar lojas nem clientes.
    Suporta formatos Alimentar (33 cols), Mobiliário (41 cols) e outros tabulados.
    """
    proj = get_projeto(project_id)
    if not proj or (proj["empresa_id"] != current_user.empresa_id and not getattr(current_user, "is_superadmin", False)):
        raise HTTPException(status_code=403, detail="Não tem permissão para aceder a este projeto.")

    try:
        def _decode_file(raw_bytes: bytes) -> str:
            for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252"]:
                try:
                    return raw_bytes.decode(enc)
                except Exception:
                    continue
            return raw_bytes.decode("utf-8", errors="ignore")

        def _parse_flt(val_str: Any, default: float = 0.0) -> float:
            if val_str is None or val_str == "":
                return default
            s = str(val_str).strip().replace(",", ".")
            try:
                return float(s)
            except Exception:
                return default

        # 1. Obter snapshot atual para preservar armazéns e clientes
        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT payload_json FROM snapshots WHERE projeto_id = ? ORDER BY id DESC LIMIT 1", (project_id,))
            snap_row = cursor.fetchone()

        existing_state = deserialize_state(snap_row["payload_json"]) if snap_row and snap_row["payload_json"] else {}

        raw_wh = _pick_first_valid(
            existing_state.get("warehouses_geocoded"),
            existing_state.get("warehouses_used"),
            existing_state.get("warehouses"),
            existing_state.get("df_warehouses")
        )
        wh_rows = []
        store_map = {}
        if raw_wh is not None:
            df_wh = raw_wh if isinstance(raw_wh, pd.DataFrame) else pd.DataFrame(raw_wh)
            if not df_wh.empty:
                for _, r in df_wh.iterrows():
                    w_name = str(r.get("Nome_Armazem", r.get("name", ""))).strip()
                    if w_name:
                        wh_item = {"Nome_Armazem": w_name}
                        wh_rows.append(wh_item)
                        norm_k = re.sub(r'[^a-zA-Z0-9]', '', w_name.lower())
                        store_map[norm_k] = wh_item
                        store_map[w_name.lower()] = wh_item

        default_wh_name = wh_rows[0]["Nome_Armazem"] if wh_rows else "Armazém Principal"

        # 2. Ler ficheiros de frota
        fleet_dict = {}
        veh_code_to_name = {}
        drivers_list = []
        fleet_rows_for_db = []

        for f in files:
            content_bytes = await f.read()
            raw_lines = _extract_tabular_lines(f.filename or "", content_bytes)
            if not raw_lines:
                continue

            for line in raw_lines:
                parts = line.split("\t")
                if len(parts) < 2:
                    continue

                num_cols = len(parts)

                # Formato Alimentar (~33 colunas)
                if num_cols < 38:
                    v_id = parts[0].strip().replace('\ufeff', '')
                    v_plate = parts[1].strip() if len(parts) > 1 else ""
                    v_name = f"Viatura {v_id} ({v_plate})" if v_plate else f"Viatura {v_id}"
                    d_id = parts[2].strip() if len(parts) > 2 else ""
                    d_name = parts[3].strip() if len(parts) > 3 else ""
                    v_store_key = parts[4].strip() if len(parts) > 4 else ""
                    v_rules = parts[5].strip() if len(parts) > 5 else ""
                    v_start = parts[15].strip() if len(parts) > 15 and parts[15].strip() else "08:00:00"
                    v_end = parts[16].strip() if len(parts) > 16 and parts[16].strip() else "20:00:00"
                    v_kg = _parse_flt(parts[10], 1000.0) if len(parts) > 10 else 1000.0
                    v_vol = 10.0

                    target_wh = (
                        find_matching_warehouse_name([v_store_key, v_rules, f.filename if f.filename else ""], wh_rows) or
                        default_wh_name
                    )

                    v_obj = FleetVehicle(
                        capacidade_kg=v_kg,
                        capacidade_vol=v_vol,
                        custo_km=0.0,
                        velocidade_media=50.0,
                        horario_inicio=v_start[:5],
                        horario_fim=v_end[:5],
                        armazem=target_wh
                    )
                    v_obj.custo_hora = 0.0
                    v_obj.max_entregas = 30
                    v_obj.regras = v_rules
                    v_obj.motorista_nome = d_name
                    v_obj.codigo_veiculo = v_id
                    v_obj.codigo_motorista = d_id
                    v_obj.segunda_volta = "Não"
                    fleet_dict[v_name] = v_obj
                    veh_code_to_name[v_id] = v_name

                    fleet_rows_for_db.append({
                        "veiculo": v_name,
                        "capacidade_kg": v_kg,
                        "capacidade_volume": v_vol,
                        "custo_km": 0.0,
                        "velocidade_media": 50.0,
                        "horario_inicio": v_start[:5],
                        "horario_fim": v_end[:5],
                        "armazem": target_wh,
                        "regras": v_rules,
                        "max_entregas": 30,
                        "motorista_nome": d_name,
                        "motorista_telemovel": "910000000",
                        "codigo_veiculo": v_id,
                        "codigo_motorista": d_id,
                        "is_active": 1,
                        "segunda_volta": "Não"
                    })

                    if d_name:
                        drivers_list.append({
                            "name": d_name,
                            "pin": "1234",
                            "phone": "910000000",
                            "vehicle": v_name,
                            "matricula": v_plate,
                            "route": v_name,
                            "is_active": 1
                        })

                # Formato Mobiliário (~41 colunas)
                else:
                    v_id = parts[0].strip().replace('\ufeff', '')
                    v_name = parts[1].strip() or f"Viatura {v_id}"
                    d_id = parts[2].strip() if len(parts) > 2 else ""
                    d_name = parts[3].strip() if len(parts) > 3 else ""
                    v_store_id = parts[4].strip() if len(parts) > 4 else ""
                    v_rules = parts[6].strip() if len(parts) > 6 else ""
                    v_kg = _parse_flt(parts[11], 1000.0) if len(parts) > 11 else 1000.0
                    raw_vol = _parse_flt(parts[13], 10.0) if len(parts) > 13 else 10.0
                    v_vol = round(raw_vol / 1000.0, 2) if raw_vol > 50 else raw_vol
                    v_max = int(_parse_flt(parts[15], 30)) if len(parts) > 15 else 30
                    v_start = parts[19].strip() if len(parts) > 19 and parts[19].strip() else "08:00"
                    v_end = parts[20].strip() if len(parts) > 20 and parts[20].strip() else "20:00"

                    target_wh = default_wh_name
                    if v_store_id:
                        norm_sk = re.sub(r'[^a-zA-Z0-9]', '', v_store_id.lower())
                        for k, s in store_map.items():
                            if k in norm_sk or norm_sk in k:
                                target_wh = s["Nome_Armazem"]
                                break

                    v_obj = FleetVehicle(
                        capacidade_kg=v_kg,
                        capacidade_vol=v_vol,
                        custo_km=0.0,
                        velocidade_media=50.0,
                        horario_inicio=v_start[:5],
                        horario_fim=v_end[:5],
                        armazem=target_wh
                    )
                    v_obj.custo_hora = 0.0
                    v_obj.max_entregas = v_max
                    v_obj.regras = v_rules
                    v_obj.motorista_nome = d_name
                    v_obj.codigo_veiculo = v_id
                    v_obj.codigo_motorista = d_id
                    v_obj.segunda_volta = "Não"
                    fleet_dict[v_name] = v_obj

                    fleet_rows_for_db.append({
                        "veiculo": v_name,
                        "capacidade_kg": v_kg,
                        "capacidade_volume": v_vol,
                        "custo_km": 0.0,
                        "velocidade_media": 50.0,
                        "horario_inicio": v_start[:5],
                        "horario_fim": v_end[:5],
                        "armazem": target_wh,
                        "regras": v_rules,
                        "max_entregas": v_max,
                        "motorista_nome": d_name,
                        "motorista_telemovel": "910000000",
                        "codigo_veiculo": v_id,
                        "codigo_motorista": d_id,
                        "is_active": 1,
                        "segunda_volta": "Não"
                    })

                    if d_name:
                        drivers_list.append({
                            "name": d_name,
                            "pin": "1234",
                            "phone": "910000000",
                            "vehicle": v_name,
                            "matricula": "",
                            "route": v_name,
                            "is_active": 1
                        })

        if not fleet_rows_for_db:
            raise HTTPException(status_code=400, detail="Não foi possível identificar registos válidos no ficheiro de frota.")

        # 3. Guardar na tabela frota
        save_frota_projeto(project_id, fleet_rows_for_db)

        # 4. Atualizar o snapshot preservando o que já existia
        updated_state = dict(existing_state)
        updated_state["fleet_config"] = fleet_dict
        updated_state["drivers"] = drivers_list
        updated_state["motoristas"] = drivers_list
        updated_state["phase_2_complete"] = True

        payload = serialize_state(updated_state)
        snap_title = f"Importação de Frota ({datetime.now().strftime('%H:%M:%S')})"

        with get_db() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO snapshots (projeto_id, utilizador_id, fase_atual, nome_snapshot, payload_json) VALUES (?, ?, ?, ?, ?)",
                (project_id, current_user.id, 2, snap_title, payload)
            )
            conn.commit()

        return {
            "status": "success",
            "message": f"Frota importada com sucesso! ({len(fleet_rows_for_db)} viaturas registadas).",
            "num_vehicles": len(fleet_rows_for_db)
        }

    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao importar ficheiro de frota: {str(e)}")


