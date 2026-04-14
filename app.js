const loadingSection = document.getElementById('loading-section');
const errorSection = document.getElementById('error-section');
const weatherSection = document.getElementById('weather-section');
const lastUpdated = document.getElementById('last-updated');

// Default: specific area from the Yandex nowcast map link
const DEFAULT_LAT = "55.8763";
const DEFAULT_LON = "37.7154";
const DEFAULT_ZOOM = 15;

document.addEventListener('DOMContentLoaded', fetchWeather);

async function fetchWeather() {
    loadingSection.classList.remove('hidden');
    errorSection.classList.add('hidden');
    weatherSection.classList.add('hidden');

    try {
        const res = await fetch(`/api/weather?lat=${DEFAULT_LAT}&lon=${DEFAULT_LON}`);
        
        if (!res.ok) {
            throw new Error(`Server error: ${res.status}`);
        }
        
        const data = await res.json();

        if (data.error) {
            throw new Error(data.error);
        }

        updateCurrentWeather(data.current);
        updateRainForecast(data.rain_forecast);
        
        loadingSection.classList.add('hidden');
        weatherSection.classList.remove('hidden');
        
        if (data.is_specific_area) {
            lastUpdated.textContent = `Last updated: ${new Date().toLocaleTimeString()} — Hyperlocal (Meteum AI) • ${DEFAULT_LAT}°N, ${DEFAULT_LON}°E`;
        } else {
            lastUpdated.textContent = `Last updated: ${new Date().toLocaleTimeString()} (Meteum AI) — Moscow city-wide`;
        }
        
    } catch (error) {
        loadingSection.classList.add('hidden');
        showError(error.message);
    }
}

function updateCurrentWeather(current) {
    document.getElementById('temperature').textContent = `${current.temp ?? '--'}°C`;
    document.getElementById('description').textContent = `${current.condition_emoji ?? '❓'} ${current.condition_desc ?? 'Unknown'}`;
    document.getElementById('humidity').textContent = `${current.humidity ?? '--'}%`;

    // Wind direction already formatted server-side (NE, SW, etc.)
    const windDir = current.wind_direction || '';
    const windSpeed = current.wind_speed != null ? current.wind_speed : '--';
    document.getElementById('wind').textContent = windDir
        ? `${windSpeed} m/s ${windDir}`
        : `${windSpeed} m/s`;

    document.getElementById('feels-like').textContent = `${current.feels_like ?? '--'}°C`;
    document.getElementById('pressure').textContent = `${current.pressure_pa ?? '--'} hPa`;

    document.getElementById('weather-icon').src = `https://openweathermap.org/img/wn/${current.icon}@2x.png`;
}

function updateRainForecast(rainForecast) {
    const rainMessage = document.getElementById('rain-message');
    const hourlyRainDiv = document.getElementById('hourly-rain');
    hourlyRainDiv.innerHTML = '';

    // Remove any previously inserted alert divs
    const existingAlert = hourlyRainDiv.parentElement.querySelector('.alert-raw');
    if (existingAlert) {
        existingAlert.remove();
    }

    const { status, message, timeline } = rainForecast;

    if (!timeline || timeline.length === 0) {
        rainMessage.textContent = message || '✅ No rain expected in the next 2 hours';
        rainMessage.className = status === 'rain_now' || status === 'rain_coming' ? 'rain-coming' : 'no-rain';
        return;
    }

    // Display timeline items
    timeline.forEach(item => {
        const div = document.createElement('div');
        div.className = 'hourly-item';
        div.innerHTML = `
            <div class="time">${item.time}</div>
            <div class="icon">${item.icon}</div>
        `;
        hourlyRainDiv.appendChild(div);
    });

    // Update status message (alert text is already included in the message)
    rainMessage.textContent = message;
    switch (status) {
        case 'rain_now':
            rainMessage.className = 'rain-now';
            break;
        case 'rain_coming':
            rainMessage.className = 'rain-coming';
            break;
        default:
            rainMessage.className = 'no-rain';
    }
}

function showError(message) {
    errorSection.innerHTML = `
        <div class="error">
            <p>❌ Failed to load weather data from Yandex Weather</p>
            <p>${message}</p>
            <button onclick="fetchWeather()" style="margin-top: 10px; padding: 8px 16px; cursor: pointer; border-radius: 5px; border: none; background: #667eea; color: white;">Try Again</button>
        </div>
    `;
    errorSection.classList.remove('hidden');
}

// Auto-refresh every 5 minutes
setInterval(fetchWeather, 5 * 60 * 1000);
