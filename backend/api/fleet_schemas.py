"""Modelos Pydantic e funções auxiliares partilhadas pelo módulo Fleet."""
import re
import unicodedata
from typing import Any, Dict, List, Optional
import pandas as pd
from pydantic import BaseModel


def _clean_coord(val) -> float:
    if val is None or pd.isna(val):
        return 0.0
    s = str(val).strip().replace(",", ".")
    try:
        return float(s)
    except Exception:
        return 0.0


def _norm_col(s: str) -> str:
    if not s:
        return ""
    s = str(s).strip().lower()
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c))


def _match_col(df_columns, candidates):
    cand_norms = [_norm_col(c) for c in candidates]
    for col in df_columns:
        if _norm_col(col) in cand_norms:
            return col
    for col in df_columns:
        c_norm = _norm_col(col)
        for cand in cand_norms:
            if cand in c_norm or c_norm in cand:
                return col
    return None


def _pick_first_valid(*candidates):
    for c in candidates:
        if c is not None:
            if isinstance(c, pd.DataFrame):
                if not c.empty:
                    return c
            elif isinstance(c, (dict, list, str)):
                if len(c) > 0:
                    return c
            else:
                return c
    return None


def find_matching_warehouse_name(candidates: List[str], wh_rows: List[Dict[str, Any]]) -> Optional[str]:
    """
    Associa com precisão códigos de armazém / lojas (ex: 'AUC_GUIMARAES', '[S_AUC_GUIMARAES]',
    'GUIMARAES', 'AM_005_AuchanGuimarães_frota.txt') à lista de armazéns/lojas configurados.
    """
    def _strip(s: str) -> str:
        return "".join(
            c for c in unicodedata.normalize("NFD", str(s)) if unicodedata.category(c) != "Mn"
        ).lower().strip()

    valid_candidates = [_strip(cand) for cand in candidates if cand and str(cand).strip()]
    if not valid_candidates or not wh_rows:
        return None

    for wh in wh_rows:
        w_name = str(wh.get("Nome_Armazem", wh.get("name", ""))).strip()
        w_loc = str(wh.get("Localidade", wh.get("localidade", ""))).strip()
        w_norm = _strip(w_name)
        l_norm = _strip(w_loc)

        tokens = [
            tok
            for tok in re.split(r"[^a-z0-9]+", w_norm)
            if len(tok) >= 4 and tok not in ("auchan", "loja", "armazem", "continente", "pingo", "doce", "centro")
        ]
        if l_norm and len(l_norm) >= 4 and l_norm not in tokens:
            tokens.append(l_norm)

        for cand in valid_candidates:
            if w_norm and (w_norm in cand or cand in w_norm):
                return w_name
            cand_exp = re.sub(r"\bauc[_-]?", "auchan", cand)
            if w_norm and (w_norm in cand_exp or cand_exp in w_norm):
                return w_name
            for tok in tokens:
                if tok in cand:
                    return w_name

    return None


class WarehouseItem(BaseModel):
    name: str
    address: str
    cp: Optional[str] = ""
    locality: Optional[str] = ""


class WarehouseGeocoded(BaseModel):
    name: str
    address: str
    cp: Optional[str] = ""
    locality: Optional[str] = ""
    lat: Optional[float] = 0.0
    lon: Optional[float] = 0.0
    quality: Optional[int] = 1
    open_time: Optional[str] = "06:00:00"
    close_time: Optional[str] = "22:00:00"
    load_time: Optional[int] = 30
    contact: Optional[str] = ""
    is_active: Optional[int] = 1


class VehicleItem(BaseModel):
    armazem: Optional[str] = ""
    veiculo: str
    capacidade_kg: Optional[float] = 1000.0
    capacidade_vol: Optional[float] = 10.0
    velocidade_media: Optional[float] = 50.0
    horario_inicio: Optional[str] = "08:00:00"
    horario_fim: Optional[str] = "18:00:00"
    custo_km: Optional[float] = 0.65
    custo_hora: Optional[float] = 12.50
    max_entregas: Optional[int] = 30
    regras: Optional[str] = ""
    motorista_nome: Optional[str] = ""
    motorista_telemovel: Optional[str] = ""
    is_active: Optional[int] = 1
    segunda_volta: Optional[str] = "Não"
    regresso_armazem: Optional[str] = "Sim"


class DriverItem(BaseModel):
    name: str
    pin: Optional[str] = "1234"
    vehicle: Optional[str] = ""
    matricula: Optional[str] = ""
    phone: Optional[str] = ""
    route: Optional[str] = ""
    is_active: Optional[int] = 1


class ReasonItem(BaseModel):
    code: Optional[str] = ""
    reason: str
    category: Optional[str] = "Geral"
    action_required: Optional[str] = "Reagendar"
    is_active: Optional[int] = 1


class RuleItem(BaseModel):
    tag_veiculo: str = ""
    tag_entrega: str = ""
    permissao: Optional[str] = "SIM"
    descricao: Optional[str] = ""
    is_active: Optional[int] = 1


class FleetSaveRequest(BaseModel):
    fleet: List[VehicleItem] = []
    warehouses: List[WarehouseGeocoded] = []
    rules_matrix: List[RuleItem] = []
    drivers: List[DriverItem] = []
    reasons: List[ReasonItem] = []
    clients: Optional[List[Dict[str, Any]]] = None
