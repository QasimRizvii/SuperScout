"""
SuperScout Backend — Configurable Live Weather Intelligence Service

Supports pluggable WeatherProvider adapters:
- OpenMeteoWeatherProvider (live HTTPS API, zero API key required)
- OpenWeatherMapProvider (optional when OPENWEATHER_API_KEY is configured)

Handles failures gracefully and distinguishes unavailable data from zero values.
"""
from abc import ABC, abstractmethod
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.models.stadium import StadiumProfile
from app.schemas.stadium import HourlyForecastPoint, WeatherIntelligenceResponse

# WMO Weather interpretation codes used by Open-Meteo
_WMO_LABELS: Dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    61: "Slight Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    80: "Rain Showers",
    81: "Moderate Showers",
    82: "Violent Showers",
    95: "Thunderstorm",
}

# Process-local short TTL cache keyed by (provider, rounded_lat, rounded_lon)
_WEATHER_CACHE: Dict[Tuple[str, float, float], Tuple[float, WeatherIntelligenceResponse]] = {}


class WeatherProvider(ABC):
    """Abstract weather provider adapter for interchangeable external APIs."""

    provider_name: str = "base"

    @abstractmethod
    def fetch_forecast(self, stadium: StadiumProfile) -> WeatherIntelligenceResponse:
        raise NotImplementedError


class OpenMeteoWeatherProvider(WeatherProvider):
    """Real live forecast provider via Open-Meteo public forecast endpoint."""

    provider_name = "open_meteo"

    def fetch_forecast(self, stadium: StadiumProfile) -> WeatherIntelligenceResponse:
        now_iso = datetime.now(timezone.utc).isoformat()
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": stadium.latitude,
            "longitude": stadium.longitude,
            "timezone": stadium.timezone or "auto",
            "current": (
                "temperature_2m,relative_humidity_2m,apparent_temperature,"
                "precipitation,rain,weather_code,cloud_cover,pressure_msl,"
                "wind_speed_10m,wind_direction_10m"
            ),
            "hourly": (
                "temperature_2m,relative_humidity_2m,precipitation_probability,"
                "precipitation,weather_code,cloud_cover,pressure_msl,visibility,"
                "wind_speed_10m,wind_direction_10m"
            ),
            "forecast_days": 2,
        }
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url, params=params)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return WeatherIntelligenceResponse(
                stadium_id=stadium.id,
                stadium_name=stadium.name,
                provider_name=self.provider_name,
                status="unavailable",
                error_message=f"Open-Meteo weather feed unreachable: {type(exc).__name__}",
                fetched_at=now_iso,
                timezone=stadium.timezone or "UTC",
                condition="Unavailable",
                match_window_summary="Live weather temporarily unavailable; check atmospheric assumptions manually.",
            )

        cur = data.get("current") or {}
        hourly = data.get("hourly") or {}
        times: List[str] = hourly.get("time") or []

        def _h_val(key: str, idx: int) -> Optional[float]:
            arr = hourly.get(key) or []
            if idx < len(arr) and arr[idx] is not None:
                return float(arr[idx])
            return None

        hourly_points: List[HourlyForecastPoint] = []
        max_points = min(12, len(times))
        for i in range(max_points):
            wcode = _h_val("weather_code", i)
            vis_m = _h_val("visibility", i)
            hourly_points.append(
                HourlyForecastPoint(
                    time_iso=str(times[i]),
                    temperature_c=_h_val("temperature_2m", i),
                    humidity_pct=_h_val("relative_humidity_2m", i),
                    rain_probability_pct=_h_val("precipitation_probability", i),
                    precipitation_mm=_h_val("precipitation", i),
                    wind_speed_kmh=_h_val("wind_speed_10m", i),
                    wind_direction_deg=_h_val("wind_direction_10m", i),
                    cloud_cover_pct=_h_val("cloud_cover", i),
                    visibility_km=round(vis_m / 1000.0, 1) if vis_m is not None else None,
                    condition=_WMO_LABELS.get(int(wcode), "Mixed Conditions") if wcode is not None else "Unavailable",
                )
            )

        cur_code = cur.get("weather_code")
        cur_vis_km = hourly_points[0].visibility_km if hourly_points else None
        cur_rain_prob = hourly_points[0].rain_probability_pct if hourly_points else None

        next_4h = hourly_points[:4]
        rain_peaks = [p.rain_probability_pct for p in next_4h if p.rain_probability_pct is not None]
        wind_peaks = [p.wind_speed_kmh for p in next_4h if p.wind_speed_kmh is not None]
        if next_4h:
            peak_rain = max(rain_peaks) if rain_peaks else None
            peak_wind = max(wind_peaks) if wind_peaks else None
            match_summary = (
                f"Next 4h window: {hourly_points[0].condition}; "
                f"rain risk up to {peak_rain:.0f}%, peak breeze {peak_wind:.1f} km/h."
                if peak_rain is not None and peak_wind is not None
                else f"Next 4h window outlook: {hourly_points[0].condition}."
            )
        else:
            match_summary = "Hourly match window unavailable from upstream provider."

        return WeatherIntelligenceResponse(
            stadium_id=stadium.id,
            stadium_name=stadium.name,
            provider_name=self.provider_name,
            status="live",
            error_message=None,
            fetched_at=now_iso,
            timezone=str(data.get("timezone") or stadium.timezone or "UTC"),
            temperature_c=float(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None,
            feels_like_c=float(cur["apparent_temperature"]) if cur.get("apparent_temperature") is not None else None,
            humidity_pct=float(cur["relative_humidity_2m"]) if cur.get("relative_humidity_2m") is not None else None,
            pressure_hpa=float(cur["pressure_msl"]) if cur.get("pressure_msl") is not None else None,
            cloud_cover_pct=float(cur["cloud_cover"]) if cur.get("cloud_cover") is not None else None,
            rain_probability_pct=cur_rain_prob,
            rainfall_mm=float(cur["rain"]) if cur.get("rain") is not None else None,
            visibility_km=cur_vis_km,
            wind_speed_kmh=float(cur["wind_speed_10m"]) if cur.get("wind_speed_10m") is not None else None,
            wind_direction_deg=float(cur["wind_direction_10m"]) if cur.get("wind_direction_10m") is not None else None,
            condition=_WMO_LABELS.get(int(cur_code), "Clear / Mixed") if cur_code is not None else "Unavailable",
            hourly_forecast=hourly_points,
            match_window_summary=match_summary,
        )


class OpenWeatherMapProvider(WeatherProvider):
    """Configurable OpenWeatherMap 2.5 adapter activated when OPENWEATHER_API_KEY is supplied."""

    provider_name = "openweathermap"

    def fetch_forecast(self, stadium: StadiumProfile) -> WeatherIntelligenceResponse:
        settings = get_settings()
        now_iso = datetime.now(timezone.utc).isoformat()
        api_key = (settings.OPENWEATHER_API_KEY or "").strip()
        if not api_key:
            return WeatherIntelligenceResponse(
                stadium_id=stadium.id,
                stadium_name=stadium.name,
                provider_name=self.provider_name,
                status="unavailable",
                error_message="OPENWEATHER_API_KEY is not configured. Configure it in server environment variables or switch provider to open_meteo.",
                fetched_at=now_iso,
                timezone=stadium.timezone or "UTC",
                condition="Unavailable",
                match_window_summary="OpenWeatherMap API key missing; zero values are not substituted.",
            )

        try:
            with httpx.Client(timeout=8.0) as client:
                cur_r = client.get(
                    "https://api.openweathermap.org/data/2.5/weather",
                    params={
                        "lat": stadium.latitude,
                        "lon": stadium.longitude,
                        "appid": api_key,
                        "units": "metric",
                    },
                )
                cur_r.raise_for_status()
                cur_d = cur_r.json()

                fc_r = client.get(
                    "https://api.openweathermap.org/data/2.5/forecast",
                    params={
                        "lat": stadium.latitude,
                        "lon": stadium.longitude,
                        "appid": api_key,
                        "units": "metric",
                        "cnt": 8,
                    },
                )
                fc_r.raise_for_status()
                fc_d = fc_r.json()
        except Exception as exc:
            return WeatherIntelligenceResponse(
                stadium_id=stadium.id,
                stadium_name=stadium.name,
                provider_name=self.provider_name,
                status="unavailable",
                error_message=f"OpenWeatherMap request failed: {type(exc).__name__}",
                fetched_at=now_iso,
                timezone=stadium.timezone or "UTC",
                condition="Unavailable",
            )

        main = cur_d.get("main") or {}
        wind = cur_d.get("wind") or {}
        clouds = cur_d.get("clouds") or {}
        rain = cur_d.get("rain") or {}
        weather_list = cur_d.get("weather") or [{}]
        vis_m = cur_d.get("visibility")

        hourly_points: List[HourlyForecastPoint] = []
        for item in (fc_d.get("list") or []):
            imain = item.get("main") or {}
            iwind = item.get("wind") or {}
            iw = (item.get("weather") or [{}])[0]
            hourly_points.append(
                HourlyForecastPoint(
                    time_iso=str(item.get("dt_txt") or ""),
                    temperature_c=float(imain["temp"]) if imain.get("temp") is not None else None,
                    humidity_pct=float(imain["humidity"]) if imain.get("humidity") is not None else None,
                    rain_probability_pct=round(float(item["pop"]) * 100.0, 0) if item.get("pop") is not None else None,
                    precipitation_mm=float((item.get("rain") or {}).get("3h", 0.0)) if item.get("rain") else None,
                    wind_speed_kmh=round(float(iwind["speed"]) * 3.6, 1) if iwind.get("speed") is not None else None,
                    wind_direction_deg=float(iwind["deg"]) if iwind.get("deg") is not None else None,
                    cloud_cover_pct=float((item.get("clouds") or {}).get("all")) if item.get("clouds") else None,
                    visibility_km=round(float(item["visibility"]) / 1000.0, 1) if item.get("visibility") is not None else None,
                    condition=str(iw.get("description") or "Mixed").title(),
                )
            )

        wind_mps = wind.get("speed")
        return WeatherIntelligenceResponse(
            stadium_id=stadium.id,
            stadium_name=stadium.name,
            provider_name=self.provider_name,
            status="live",
            fetched_at=now_iso,
            timezone=stadium.timezone or "UTC",
            temperature_c=float(main["temp"]) if main.get("temp") is not None else None,
            feels_like_c=float(main["feels_like"]) if main.get("feels_like") is not None else None,
            humidity_pct=float(main["humidity"]) if main.get("humidity") is not None else None,
            pressure_hpa=float(main["pressure"]) if main.get("pressure") is not None else None,
            cloud_cover_pct=float(clouds["all"]) if clouds.get("all") is not None else None,
            rain_probability_pct=hourly_points[0].rain_probability_pct if hourly_points else None,
            rainfall_mm=float(rain["1h"]) if rain.get("1h") is not None else None,
            visibility_km=round(float(vis_m) / 1000.0, 1) if vis_m is not None else None,
            wind_speed_kmh=round(float(wind_mps) * 3.6, 1) if wind_mps is not None else None,
            wind_direction_deg=float(wind["deg"]) if wind.get("deg") is not None else None,
            condition=str(weather_list[0].get("description") or "Clear").title(),
            hourly_forecast=hourly_points,
            match_window_summary=f"Forecast via OpenWeatherMap: {hourly_points[0].condition if hourly_points else 'Available'}.",
        )


class WeatherService:
    @staticmethod
    def get_provider(provider_override: Optional[str] = None) -> WeatherProvider:
        settings = get_settings()
        choice = (provider_override or settings.WEATHER_PROVIDER or "open_meteo").strip().lower()
        if choice == "openweathermap":
            return OpenWeatherMapProvider()
        return OpenMeteoWeatherProvider()

    @staticmethod
    def get_stadium_weather(
        stadium: StadiumProfile,
        *,
        provider_override: Optional[str] = None,
        force_refresh: bool = False,
    ) -> WeatherIntelligenceResponse:
        settings = get_settings()
        provider = WeatherService.get_provider(provider_override)
        cache_key = (provider.provider_name, round(stadium.latitude, 3), round(stadium.longitude, 3))
        ttl = max(30, int(settings.WEATHER_CACHE_TTL_SECONDS))
        now_ts = time.time()

        if not force_refresh and cache_key in _WEATHER_CACHE:
            cached_ts, cached_val = _WEATHER_CACHE[cache_key]
            if (now_ts - cached_ts) < ttl:
                return cached_val

        res = provider.fetch_forecast(stadium)
        if res.status == "live":
            _WEATHER_CACHE[cache_key] = (now_ts, res)
        return res

