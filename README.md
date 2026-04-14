# Moscow Hyperlocal Weather

Real-time weather forecast for Moscow powered by **Yandex Weather (Meteum AI)**. Shows current conditions and a precise 2-hour rain prediction for any specific location.

## Features

- **Hyperlocal nowcast** — street-level precipitation forecast using Yandex's Meteum AI radar data
- **Current weather** — temperature, feels-like, humidity, wind, pressure
- **2-hour rain timeline** — minute-by-minute rain prediction with visual indicators
- **English interface** — Russian weather data translated to English
- **No API key needed** — scrapes Yandex Weather directly (free)
- **Auto-refresh** — updates every 5 minutes

## Tech Stack

- **Backend**: Python `http.server` (stdlib, no dependencies)
- **Frontend**: Vanilla HTML/CSS/JavaScript
- **Data source**: Yandex Weather (Meteum AI) — `yandex.com/weather`

## Quick Start

```bash
python server.py
```

Then open http://localhost:8080 in your browser.

## API

### Get weather for specific coordinates

```
GET /api/weather?lat=55.8763&lon=37.7154
```

### Get city-wide Moscow weather

```
GET /api/weather
```

### Response format

```json
{
  "current": {
    "temp": 13,
    "feels_like": 8,
    "humidity": 24,
    "wind_speed": 3.0,
    "wind_direction": "NE",
    "pressure_pa": 1004,
    "condition": "overcast",
    "condition_desc": "Overcast",
    "condition_emoji": "☁️",
    "icon": "04d"
  },
  "rain_forecast": {
    "status": "no_rain",
    "message": "✅ No precipitation expected for the next 2 hours",
    "timeline": [
      {"time": "12:46", "icon": "☁️", "is_rain": false},
      ...
    ]
  },
  "is_specific_area": true,
  "timestamp": "2026-04-14T12:46:33+03:00"
}
```

### Rain forecast statuses

| Status | Meaning |
|---|---|
| `no_rain` | No precipitation expected |
| `rain_coming` | Rain expected within 2 hours |
| `rain_now` | Precipitation detected right now |

## How It Works

1. **Nowcast map page** — Scrapes Yandex's nowcast map (`/maps/nowcast`) for the exact coordinates to get Meteum AI's `precStrength` and `precType` (real-time radar data)
2. **City weather page** — Fetches the main weather page to get humidity, wind speed/direction, and feels-like temperature
3. **Alert parsing** — Extracts the 2-hour precipitation alert from Yandex's embedded data, translating Russian text to English
4. **Timeline** — Builds a 20-minute interval forecast for the next 2 hours

## File Structure

```
├── index.html      # Frontend HTML
├── style.css       # Styling
├── app.js          # Frontend logic
├── server.py       # Python backend (Yandex scraper)
└── README.md       # This file
```

## Note

This scrapes Yandex Weather's public pages. For production use, consider using the official [Yandex Weather API](https://yandex.com/dev/weather/) (paid) or [Open-Meteo](https://open-meteo.com/) (free, no key needed).
