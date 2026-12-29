import httpx
import time
from typing import Any


class WeatherProviderError(RuntimeError):
    pass


class OpenMeteoProvider:
    def __init__(self, forecast_url: str, marine_url: str, geocoding_url: str, timeout_seconds: float):
        self.forecast_url = forecast_url
        self.marine_url = marine_url
        self.geocoding_url = geocoding_url
        self.timeout_seconds = timeout_seconds

    def geocode(self, place: str) -> dict[str, Any] | None:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.get(self.geocoding_url, params={"name": place, "count": 1, "language": "en", "format": "json"})
                response.raise_for_status()
                results = response.json().get("results") or []
                return results[0] if results else None
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherProviderError(f"Open-Meteo geocoding request failed: {exc}") from exc

    def forecast(self, latitude: float, longitude: float) -> dict[str, Any]:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,precipitation,wind_speed_10m,wind_direction_10m,wind_gusts_10m,visibility,weather_code",
            "hourly": "temperature_2m,precipitation,wind_speed_10m,wind_direction_10m,wind_gusts_10m,visibility,weather_code",
            "timezone": "auto",
            "forecast_days": 7,
        }
        return self._get(self.forecast_url, params)

    def marine(self, latitude: float, longitude: float) -> dict[str, Any]:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "wave_height,wave_direction,wave_period,swell_wave_height,swell_wave_direction,swell_wave_period",
            "timezone": "auto",
            "forecast_days": 7,
        }
        return self._get(self.marine_url, params)

    def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                last_error = None
                for attempt in range(2):
                    try:
                        response = client.get(url, params=params)
                        response.raise_for_status()
                        return response.json()
                    except httpx.HTTPError as exc:
                        last_error = exc
                        if attempt == 0:
                            time.sleep(0.2)
                raise WeatherProviderError("Open-Meteo request failed after one retry.") from last_error
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherProviderError(f"Open-Meteo weather request failed: {exc}") from exc
