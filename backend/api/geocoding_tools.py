"""Ferramentas rápidas de georreferenciação 1-clique para ficheiros WinRoute (Mobiliário e Alimentar)."""
import io
import os
from typing import Tuple
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from backend.api.auth import UserResponse, get_current_user
from utils.geocoder_engine import WaterfallGeocoder

DB_GEO_PATH = os.getenv("DB_GEO_PATH", "geocoding.db")

router = APIRouter()


def _decode_text_preserving_encoding(content_bytes: bytes) -> Tuple[str, str, str]:
    decoded_text = None
    detected_encoding = "latin1"
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin1"):
        try:
            decoded_text = content_bytes.decode(enc)
            detected_encoding = enc
            break
        except Exception:
            continue
    if not decoded_text:
        decoded_text = content_bytes.decode("latin1", errors="ignore")
        detected_encoding = "latin1"
    eol = "\r\n" if "\r\n" in decoded_text else "\n"
    return decoded_text, detected_encoding, eol


def _build_geocoder() -> WaterfallGeocoder:
    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    db_path = DB_GEO_PATH if os.path.isabs(DB_GEO_PATH) else os.path.join(root_dir, DB_GEO_PATH)
    return WaterfallGeocoder(db_path, google_api_key=os.getenv("GOOGLE_MAPS_API_KEY", ""))


def _normalize_pt_lon_lat(lon: float, lat: float) -> Tuple[float, float]:
    if lon > 0 and lat < 0:
        lon, lat = lat, lon
    elif lon > 0 and lat > 0 and lon < 30 and lat > 30:
        lon = -abs(lon)
    return lon, lat


def _resolve_and_write_coords(
    parts: list,
    geocoder: WaterfallGeocoder,
    addr: str,
    cp: str,
    loc: str,
    lon_idx: int,
    lat_idx: int,
) -> str:
    """Devolve 'already', 'geocoded' ou 'not_found'."""
    curr_lon = parts[lon_idx].strip() if len(parts) > lon_idx else ""
    curr_lat = parts[lat_idx].strip() if len(parts) > lat_idx else ""

    if curr_lon and curr_lat:
        try:
            clon = float(curr_lon.replace(",", "."))
            clat = float(curr_lat.replace(",", "."))
            if clon != 0 and clat != 0:
                if clon > 0 and clat < 0:
                    clon, clat = clat, clon
                    while len(parts) <= max(lon_idx, lat_idx):
                        parts.append("")
                    parts[lon_idx] = f"{clon:.6f}".replace(".", ",")
                    parts[lat_idx] = f"{clat:.6f}".replace(".", ",")
                return "already"
        except Exception:
            pass

    if not (addr or cp):
        return "skip"

    res = None
    try:
        r_tuple = geocoder.resolve_address(addr, cp, loc, fast_mode=True)
        res = r_tuple[0] if isinstance(r_tuple, tuple) else r_tuple
    except Exception:
        res = None

    lat = res.get("lat") if res else None
    lon = res.get("lon") if res else None
    if lat and lon and float(lat) != 0 and float(lon) != 0:
        flon, flat = _normalize_pt_lon_lat(float(lon), float(lat))
        while len(parts) <= max(lon_idx, lat_idx):
            parts.append("")
        parts[lon_idx] = f"{flon:.6f}".replace(".", ",")
        parts[lat_idx] = f"{flat:.6f}".replace(".", ",")
        return "geocoded"
    return "not_found"


def _build_streaming_txt_response(
    out_lines: list,
    eol: str,
    detected_encoding: str,
    orig_filename: str,
    default_filename: str,
    total_clients: int,
    newly_geocoded: int,
    already_geocoded: int,
    not_found: int,
) -> StreamingResponse:
    out_content = eol.join(out_lines) + eol
    out_bytes = out_content.encode(detected_encoding, errors="replace")
    orig_fn = orig_filename or default_filename
    safe_fn = orig_fn if orig_fn.startswith("Geo_") else f"Geo_{orig_fn}"
    headers = {
        "Content-Disposition": f'attachment; filename="{safe_fn}"',
        "Access-Control-Expose-Headers": "Content-Disposition, X-Total-Count, X-Geocoded-Count, X-Already-Count, X-NotFound-Count",
        "X-Total-Count": str(total_clients),
        "X-Geocoded-Count": str(newly_geocoded),
        "X-Already-Count": str(already_geocoded),
        "X-NotFound-Count": str(not_found),
    }
    return StreamingResponse(
        io.BytesIO(out_bytes),
        media_type="text/plain; charset=" + detected_encoding,
        headers=headers,
    )


@router.post("/tools/georeference-services")
async def tool_georeference_services(
    file: UploadFile = File(...),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Ferramenta rápida autónoma para Mobiliário (ex: WinRoute Services.txt):
      - Levantamentos (Colunas D a P): Morada F(5), CP G(6), Loc H(7) -> J(9)=Lon, K(10)=Lat
      - Entregas (Colunas Q a AC): Morada S(18), CP T(19), Loc U(20) -> W(22)=Lon, X(23)=Lat
    """
    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(status_code=400, detail="Ficheiro vazio.")

    decoded_text, detected_encoding, eol = _decode_text_preserving_encoding(content_bytes)
    geocoder = _build_geocoder()

    total_clients = already_geocoded = newly_geocoded = not_found = 0
    out_lines = []

    for line in decoded_text.splitlines():
        if not line.strip():
            out_lines.append(line)
            continue
        parts = line.split("\t")
        if len(parts) < 8:
            out_lines.append(line)
            continue

        total_clients += 1
        line_modified = False

        p_code = parts[3].strip() if len(parts) > 3 else ""
        p_name = parts[4].strip() if len(parts) > 4 else ""
        p_addr = parts[5].strip() if len(parts) > 5 else ""
        p_cp = parts[6].strip() if len(parts) > 6 else ""
        p_loc = parts[7].strip() if len(parts) > 7 else ""
        if p_code or p_name or p_addr or p_cp:
            before = (parts[9] if len(parts) > 9 else "", parts[10] if len(parts) > 10 else "")
            status = _resolve_and_write_coords(parts, geocoder, p_addr, p_cp, p_loc, 9, 10)
            if status == "already":
                already_geocoded += 1
                if (parts[9] if len(parts) > 9 else "", parts[10] if len(parts) > 10 else "") != before:
                    line_modified = True
            elif status == "geocoded":
                newly_geocoded += 1
                line_modified = True
            elif status == "not_found":
                not_found += 1

        d_code = parts[16].strip() if len(parts) > 16 else ""
        d_name = parts[17].strip() if len(parts) > 17 else ""
        d_addr = parts[18].strip() if len(parts) > 18 else ""
        d_cp = parts[19].strip() if len(parts) > 19 else ""
        d_loc = parts[20].strip() if len(parts) > 20 else ""
        if d_code or d_name or d_addr or d_cp:
            before = (parts[22] if len(parts) > 22 else "", parts[23] if len(parts) > 23 else "")
            status = _resolve_and_write_coords(parts, geocoder, d_addr, d_cp, d_loc, 22, 23)
            if status == "already":
                already_geocoded += 1
                if (parts[22] if len(parts) > 22 else "", parts[23] if len(parts) > 23 else "") != before:
                    line_modified = True
            elif status == "geocoded":
                newly_geocoded += 1
                line_modified = True
            elif status == "not_found":
                not_found += 1

        out_lines.append("\t".join(parts) if line_modified else line)

    return _build_streaming_txt_response(
        out_lines, eol, detected_encoding, file.filename, "Services.txt",
        total_clients, newly_geocoded, already_geocoded, not_found,
    )


@router.post("/tools/georeference-alimentar")
async def tool_georeference_alimentar(
    file: UploadFile = File(...),
    current_user: UserResponse = Depends(get_current_user),
):
    """
    Ferramenta rápida autónoma para Distribuição Alimentar (WinRoute pedidos.txt):
      - Morada W(22), CP X(23), Loc Y(24) -> AA(26)=Lon, AB(27)=Lat
    """
    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(status_code=400, detail="Ficheiro vazio.")

    decoded_text, detected_encoding, eol = _decode_text_preserving_encoding(content_bytes)
    geocoder = _build_geocoder()

    total_clients = already_geocoded = newly_geocoded = not_found = 0
    out_lines = []

    for line in decoded_text.splitlines():
        if not line.strip():
            out_lines.append(line)
            continue
        parts = line.split("\t")
        if len(parts) < 25:
            out_lines.append(line)
            continue

        total_clients += 1
        before = (parts[26] if len(parts) > 26 else "", parts[27] if len(parts) > 27 else "")
        addr = parts[22].strip() if len(parts) > 22 else ""
        cp = parts[23].strip() if len(parts) > 23 else ""
        loc = parts[24].strip() if len(parts) > 24 else ""

        status = _resolve_and_write_coords(parts, geocoder, addr, cp, loc, 26, 27)
        if status == "already":
            already_geocoded += 1
            after = (parts[26] if len(parts) > 26 else "", parts[27] if len(parts) > 27 else "")
            out_lines.append("\t".join(parts) if after != before else line)
        elif status == "geocoded":
            newly_geocoded += 1
            out_lines.append("\t".join(parts))
        else:
            if status == "not_found":
                not_found += 1
            out_lines.append(line)

    return _build_streaming_txt_response(
        out_lines, eol, detected_encoding, file.filename, "Pedidos.txt",
        total_clients, newly_geocoded, already_geocoded, not_found,
    )
