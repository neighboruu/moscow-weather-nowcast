import json
import re
import ssl
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timezone, timedelta
import os
import time

MOSCOW_TZ = timezone(timedelta(hours=3))

HEADERS_EN = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

CONDITION_MAP = {
    "clear": {"emoji": "☀️", "desc": "Clear sky", "icon": "01d"},
    "partly-cloudy": {"emoji": "⛅", "desc": "Partly cloudy", "icon": "02d"},
    "cloudy": {"emoji": "☁️", "desc": "Cloudy", "icon": "03d"},
    "overcast": {"emoji": "☁️", "desc": "Overcast", "icon": "04d"},
    "light-rain": {"emoji": "🌦️", "desc": "Light rain", "icon": "10d"},
    "rain": {"emoji": "🌧️", "desc": "Rain", "icon": "10d"},
    "heavy-rain": {"emoji": "🌧️", "desc": "Heavy rain", "icon": "09d"},
    "rain-with-thunder": {"emoji": "⛈️", "desc": "Thunderstorm", "icon": "11d"},
    "thunderstorm": {"emoji": "⛈️", "desc": "Thunderstorm", "icon": "11d"},
    "light-snow": {"emoji": "🌨️", "desc": "Light snow", "icon": "13d"},
    "snow": {"emoji": "❄️", "desc": "Snow", "icon": "13d"},
    "sleet": {"emoji": "🌨️", "desc": "Sleet", "icon": "13d"},
    "fog": {"emoji": "🌫️", "desc": "Fog", "icon": "50d"},
}

# Wind direction abbreviations
WIND_DIR_ABBREV = {
    "NORTH": "N", "NORTH_EAST": "NE", "EAST": "E", "SOUTH_EAST": "SE",
    "SOUTH": "S", "SOUTH_WEST": "SW", "WEST": "W", "NORTH_WEST": "NW",
}

PREC_STRENGTH_RAIN = {"WEAK", "MODERATE", "STRONG"}
PREC_TYPE_RAIN = {"rain", "shower", "mixed"}

ALERT_TRANSLATIONS = {
    "В ближайшие 2 часа осадков не ожидается": "No precipitation expected for the next 2 hours",
    "В течение часа ожидается дождь": "Rain expected within the hour",
    "дождь ожидается": "Rain expected",
    "осадков не ожидается": "No precipitation expected",
    "ожидается дождь": "Rain expected",
    "В течение часа осадков не ожидается": "No precipitation expected within the hour",
}


def fetch_page(url, headers=None, retries=2):
    """Fetch a page with retry logic. Returns unescaped HTML."""
    ctx = ssl.create_default_context()
    req_headers = headers or HEADERS_EN

    for attempt in range(retries + 1):
        try:
            req = Request(url, headers=req_headers)
            with urlopen(req, timeout=15, context=ctx) as resp:
                html = resp.read().decode("utf-8")
            return html.replace('\\"', '"')
        except (URLError, HTTPError, Exception) as e:
            if attempt == retries:
                raise
            time.sleep(1)


def fetch_nowcast_map(lat, lon, zoom=15):
    """Fetch Yandex nowcast map page for specific coordinates (English version)."""
    url = f"https://yandex.com/weather/moscow/maps/nowcast?ll={lon}_{lat}&z={zoom}"
    html = fetch_page(url)
    return parse_nowcast_data(html, lat, lon)


def fetch_moscow_weather():
    """Fetch city-wide Moscow weather for humidity and extra details."""
    url = "https://yandex.com/weather/moscow"
    html = fetch_page(url, {**HEADERS_EN})
    return parse_city_weather(html)


def fetch_city_details():
    """Fetch humidity, wind, feels-like from the English city page."""
    url = "https://yandex.com/weather/moscow"
    html = fetch_page(url, {**HEADERS_EN})
    inline_scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    details = {}

    for script in inline_scripts:
        if '"fact":' not in script:
            continue
        # Search a larger section to find all fields
        section = script[script.find('"fact"'):script.find('"fact"') + 1200]

        def get(name, is_int=True):
            if is_int:
                m = re.search(rf'"{name}":(\d+)', section)
                return int(m.group(1)) if m else None
            else:
                m = re.search(rf'"{name}":(\d+\.?\d*|"[^"]*")', section)
                if m:
                    val = m.group(1).strip('"')
                    try:
                        return float(val)
                    except ValueError:
                        return val
                return None

        humidity = get("humidity")
        wind_speed = get("windSpeed", is_int=False)
        wind_dir = get("windDirection", is_int=False)
        feels_like = get("feelsLike")

        if humidity is not None:
            details["humidity"] = humidity
        if wind_speed is not None:
            details["wind_speed"] = wind_speed
        if wind_dir:
            # Yandex returns full names like NORTH_EAST, abbreviate to NE
            details["wind_direction"] = WIND_DIR_ABBREV.get(wind_dir, wind_dir)
        if feels_like is not None:
            details["feels_like"] = feels_like

        if all(k in details for k in ["humidity", "wind_speed", "feels_like"]):
            break

    return details


def parse_nowcast_data(html, lat, lon):
    """Parse nowcast map page for specific area data."""
    result = {
        "current": {},
        "rain_forecast": {"status": "unknown", "message": "Loading...", "timeline": []},
        "is_specific_area": True,
    }

    inline_scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)

    # 1. Extract current weather from fact data
    for script in inline_scripts:
        if 'precStrength' not in script:
            continue

        fact_section = script

        def extract_field(name, is_int=True):
            if is_int:
                m = re.search(rf'"{name}":(\d+)', fact_section)
                return int(m.group(1)) if m else None
            else:
                m = re.search(rf'"{name}":"([^"]*)"', fact_section)
                return m.group(1) if m else None

        temp = extract_field("temperature")
        pressure = extract_field("pressure")
        prec_strength = extract_field("precStrength", is_int=False)
        prec_type = extract_field("precType", is_int=False)
        condition = extract_field("condition", is_int=False)

        if temp is not None and condition:
            cond_raw = condition.lower()
            info = CONDITION_MAP.get(cond_raw, {"emoji": "☁️", "desc": cond_raw.title(), "icon": "04d"})
            pressure_mm = pressure

            result["current"] = {
                "temp": temp,
                "feels_like": None,  # Will be filled from city details
                "wind_speed": None,  # Will be filled from city details
                "wind_direction": "",
                "pressure_mm": pressure_mm,
                "pressure_pa": round(pressure_mm * 133.322 / 100) if pressure_mm else None,
                "condition": cond_raw,
                "condition_desc": info["desc"],
                "condition_emoji": info["emoji"],
                "icon": info["icon"],
                "prec_strength": prec_strength,
                "prec_type": prec_type,
            }
            break

    # 2. Fill in humidity/wind/feels-like from city weather page
    try:
        city_details = fetch_city_details()
        if "humidity" in city_details:
            result["current"]["humidity"] = city_details["humidity"]
        if city_details.get("wind_speed") is not None:
            result["current"]["wind_speed"] = city_details["wind_speed"]
        if "wind_direction" in city_details:
            result["current"]["wind_direction"] = city_details["wind_direction"]
        if city_details.get("feels_like") is not None:
            result["current"]["feels_like"] = city_details["feels_like"]
    except Exception:
        # Provide sensible defaults
        result["current"].setdefault("humidity", None)
        result["current"].setdefault("wind_speed", None)
        result["current"].setdefault("feels_like", result["current"].get("temp"))

    # 3. Extract alert about rain in next 2 hours
    for script in inline_scripts:
        if 'precStrength' not in script:
            continue

        alert_match = re.search(r'"alert":"([^"]*(?:осадков|дождь|снег|осадки|часа)[^"]*)"', script)
        if not alert_match:
            alert_match = re.search(r'"alert":"([^"]*(?:precipitation|rain|snow|next 2 hours)[^"]*)"', script, re.IGNORECASE)

        if alert_match:
            alert_text = alert_match.group(1)

            # Translate Russian alerts
            translated = ALERT_TRANSLATIONS.get(alert_text)
            display_text = translated if translated else alert_text

            alert_lower = alert_text.lower()
            if ("не ожидается" in alert_lower or "без осадков" in alert_lower or
                    "no precipitation" in alert_lower or "no rain" in alert_lower):
                result["rain_forecast"]["status"] = "no_rain"
                result["rain_forecast"]["message"] = "✅ " + display_text
            elif ("ожидается" in alert_lower or "начнётся" in alert_lower or "дождь" in alert_lower or
                    "expected" in alert_lower or "rain" in alert_lower):
                result["rain_forecast"]["status"] = "rain_coming"
                result["rain_forecast"]["message"] = "🌂 " + display_text
            elif "сейчас" in alert_lower or "уже" in alert_lower or "now" in alert_lower:
                result["rain_forecast"]["status"] = "rain_now"
                result["rain_forecast"]["message"] = "🌧 " + display_text
            break

    # 4. Override with precStrength if currently raining
    prec_strength = result["current"].get("prec_strength", "")
    prec_type = result["current"].get("prec_type", "")

    if prec_strength in PREC_STRENGTH_RAIN or prec_type in PREC_TYPE_RAIN:
        result["rain_forecast"]["status"] = "rain_now"
        result["rain_forecast"]["message"] = "🌧 Precipitation detected right now!"

    # 5. Build 2-hour timeline
    now = datetime.now(MOSCOW_TZ)
    rain_expected = result["rain_forecast"]["status"] in ("rain_now", "rain_coming")

    for offset in range(0, 120, 20):
        future = now + timedelta(minutes=offset)
        result["rain_forecast"]["timeline"].append({
            "time": future.strftime("%H:%M"),
            "icon": "🌧" if rain_expected else "☁️",
            "is_rain": rain_expected,
        })

    return result


def parse_city_weather(html):
    """Parse city-wide weather page (fallback)."""
    result = {
        "current": {},
        "rain_forecast": {"status": "unknown", "message": "Loading...", "timeline": []},
        "is_specific_area": False,
    }

    json_ld_match = re.search(
        r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.DOTALL
    )
    if json_ld_match:
        try:
            ld_data = json.loads(json_ld_match.group(1))
            for entity in ld_data.get("mainEntity", []):
                if "Moscow" in entity.get("name", ""):
                    summary = entity.get("acceptedAnswer", {}).get("text", "")
                    result["current"] = parse_summary(summary)

                    summary_lower = summary.lower()
                    if "no precipitation" in summary_lower or "no rain" in summary_lower:
                        result["rain_forecast"]["status"] = "no_rain"
                        result["rain_forecast"]["message"] = "✅ No rain expected for the next 2 hours"
                    elif "rain" in summary_lower:
                        result["rain_forecast"]["status"] = "rain_coming"
                        result["rain_forecast"]["message"] = "🌂 " + summary[:120]
                    break
        except (json.JSONDecodeError, KeyError):
            pass

    now = datetime.now(MOSCOW_TZ)
    for offset in range(0, 120, 20):
        future = now + timedelta(minutes=offset)
        result["rain_forecast"]["timeline"].append({
            "time": future.strftime("%H:%M"),
            "icon": "☁️",
            "is_rain": False,
        })

    return result


def parse_summary(summary):
    """Parse current weather data from JSON-LD summary text."""
    current = {}

    temp_match = re.search(r'temperature\s+\+?(-?\d+)°', summary)
    if temp_match:
        current["temp"] = int(temp_match.group(1))

    feels_match = re.search(r'feels like\s+\+?(-?\d+)°', summary)
    if feels_match:
        current["feels_like"] = int(feels_match.group(1))

    wind_match = re.search(r'(\d+\.?\d*)\s*m/s', summary)
    if wind_match:
        current["wind_speed"] = float(wind_match.group(1))

    dir_match = re.search(r'm/s,\s*(\w+)', summary)
    if dir_match:
        raw_dir = dir_match.group(1)
        current["wind_direction"] = WIND_DIR_ABBREV.get(raw_dir, raw_dir)

    hum_match = re.search(r'humidity is\s*(\d+)%', summary)
    if hum_match:
        current["humidity"] = int(hum_match.group(1))

    pres_match = re.search(r'pressure is\s*(\d+)\s*mmHg', summary)
    if pres_match:
        current["pressure_mm"] = int(pres_match.group(1))
        current["pressure_pa"] = round(current["pressure_mm"] * 133.322 / 100)

    cond_match = re.search(r'now:\s*(\w+)', summary)
    if cond_match:
        cond_raw = cond_match.group(1).lower()
        info = CONDITION_MAP.get(cond_raw, {"emoji": "☁️", "desc": cond_raw.title(), "icon": "04d"})
        current["condition"] = cond_raw
        current["condition_desc"] = info["desc"]
        current["condition_emoji"] = info["emoji"]
        current["icon"] = info["icon"]

    return current


def get_weather_response(data):
    """Build JSON response for frontend."""
    current = data.get("current", {})

    return {
        "current": {
            "temp": current.get("temp"),
            "feels_like": current.get("feels_like"),
            "condition": current.get("condition", "unknown"),
            "condition_desc": current.get("condition_desc", "Unknown"),
            "condition_emoji": current.get("condition_emoji", "❓"),
            "humidity": current.get("humidity"),
            "wind_speed": current.get("wind_speed"),
            "wind_direction": current.get("wind_direction", ""),
            "pressure_pa": current.get("pressure_pa"),
            "pressure_mm": current.get("pressure_mm"),
            "icon": current.get("icon", "04d"),
        },
        "rain_forecast": data.get("rain_forecast", {}),
        "is_specific_area": data.get("is_specific_area", False),
        "timestamp": datetime.now(MOSCOW_TZ).isoformat(),
    }


class WeatherHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self.directory = os.path.dirname(os.path.abspath(__file__))
        super().__init__(*args, directory=self.directory, **kwargs)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/weather":
            self.handle_weather_api()
        else:
            super().do_GET()

    def handle_weather_api(self):
        try:
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            lat = params.get("lat", [None])[0]
            lon = params.get("lon", [None])[0]

            if lat and lon:
                data = fetch_nowcast_map(float(lat), float(lon))
            else:
                data = fetch_moscow_weather()

            response = get_weather_response(data)
            self.send_json(response)
        except Exception as e:
            self.send_json({
                "error": str(e),
                "current": {},
                "rain_forecast": {"status": "error", "message": str(e), "timeline": []}
            })

    def send_json(self, data):
        response = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, format, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")


def run_server(port=8080):
    server = HTTPServer(("0.0.0.0", port), WeatherHandler)
    print(f"Moscow Weather Server running at http://localhost:{port}")
    print("Powered by Yandex Weather (Meteum AI)")
    print("Press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
        server.server_close()


if __name__ == "__main__":
    run_server()
