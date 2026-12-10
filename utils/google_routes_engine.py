import os
import json
import logging
import requests
from datetime import datetime

logger = logging.getLogger("georouteplan.google_routes")

USAGE_FILE = 'config/usage.json'
CONFIG_FILE = 'config/google_config.json'
DEFAULT_MONTHLY_LIMIT = int(os.getenv("GOOGLE_MONTHLY_QUOTA_LIMIT", "5000"))

def get_google_api_key():
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                key = data.get('google_maps_api_key', '')
                if key and not key.startswith('AIzaSy_YOUR'):
                    return key
    except Exception:
        pass
    return os.getenv('GOOGLE_MAPS_API_KEY', '')

def get_google_monthly_limit() -> int:
    if os.path.exists(USAGE_FILE):
        try:
            with open(USAGE_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data.get('limit'), int) and data['limit'] > 0:
                    return data['limit']
        except Exception:
            pass
    return DEFAULT_MONTHLY_LIMIT

def check_google_budget():
    """Checks monthly Google API budget against the SQLite consumos_google table."""
    try:
        from database import get_db
        limit = get_google_monthly_limit()
        with get_db() as conn:
            row = conn.execute(
                "SELECT COALESCE(SUM(num_pedidos), 0) as total FROM consumos_google WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')"
            ).fetchone()
            used = int(row["total"] or 0) if row else 0
        return used < limit
    except Exception as e:
        logger.warning("Falha ao verificar quota Google no SQLite: %s", e)
        return True

def record_google_usage(empresa_id: int = 1, projeto_id: int = 0, servico: str = "routes_traffic", num_pedidos: int = 1):
    """Records usage atomically in the SQLite consumos_google table."""
    try:
        from database import registar_consumo_google
        custo_unitario = 0.005
        custo_total = round(num_pedidos * custo_unitario, 4)
        registar_consumo_google(empresa_id, projeto_id, servico, num_pedidos, custo_total)
    except Exception as e:
        logger.error("Erro ao registar consumo Google no SQLite: %s", e)

def calculate_google_traffic_route(origin_coords: tuple, stops_coords: list, departure_time_min: int = 540, api_key: str = None, empresa_id: int = 1, projeto_id: int = 0):
    """
    Computes road route with real traffic using Google Maps Routes API (New).
    Origin & Destination: origin_coords (depot_lat, depot_lon)
    stops_coords: [(lat1, lon1), (lat2, lon2), ...]
    Returns dict with legs: duration_min, distance_km, polyline, etc.
    """
    if not api_key:
        api_key = get_google_api_key()
        
    if not api_key or not check_google_budget():
        return None

    try:
        depot_lat, depot_lon = origin_coords
        if not stops_coords:
            return None

        # Prepare intermediates for Routes API v2
        intermediates = []
        for lat, lon in stops_coords[:25]:
            intermediates.append({
                "location": {
                    "latLng": {
                        "latitude": float(lat),
                        "longitude": float(lon)
                    }
                }
            })

        routes_url = "https://routes.googleapis.com/directions/v2:computeRoutes"
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Api-Key": api_key,
            "X-Goog-FieldMask": "routes.duration,routes.distanceMeters,routes.legs,routes.polyline.encodedPolyline"
        }
        payload = {
            "origin": {
                "location": {
                    "latLng": {
                        "latitude": float(depot_lat),
                        "longitude": float(depot_lon)
                    }
                }
            },
            "destination": {
                "location": {
                    "latLng": {
                        "latitude": float(depot_lat),
                        "longitude": float(depot_lon)
                    }
                }
            },
            "intermediates": intermediates,
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_AWARE"
        }

        resp = requests.post(routes_url, headers=headers, json=payload, timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("routes"):
                record_google_usage(empresa_id, projeto_id, "routes_traffic", 1)
                
                route_obj = data["routes"][0]
                legs = route_obj.get("legs", [])
                
                legs_info = []
                total_dist_km = 0.0
                total_dur_min = 0.0
                
                for leg in legs:
                    dur_str = leg.get("duration", "0s")
                    dur_sec = int(dur_str.replace("s", "")) if "s" in dur_str else 0
                    dist_m = leg.get("distanceMeters", 0)
                    
                    dur_min = dur_sec / 60.0
                    dist_km = dist_m / 1000.0
                    
                    total_dur_min += dur_min
                    total_dist_km += dist_km
                    
                    legs_info.append({
                        "distance_km": round(dist_km, 2),
                        "duration_min": round(dur_min, 1)
                    })
                    
                return {
                    "status": "OK",
                    "total_distance_km": round(total_dist_km, 2),
                    "total_duration_min": round(total_dur_min, 1),
                    "legs": legs_info,
                    "overview_polyline": route_obj.get("polyline", {}).get("encodedPolyline", "")
                }
    except Exception as e:
        print(f"[Google Routes API Error]: {e}")
        
    return None
