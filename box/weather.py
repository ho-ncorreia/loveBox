"""Météo pour l'écran d'accueil de la LoveBox.

Utilise l'API gratuite Open-Meteo (https://open-meteo.com), sans clé API,
via une simple requête HTTPS sortante. Rafraîchie en arrière-plan.
"""
import json
import logging
import threading
import urllib.request

log = logging.getLogger("lovebox.weather")

# Codes météo WMO -> (libellé français, type d'icône)
WMO_CODES = {
    0: ("Ensoleillé", "sun"),
    1: ("Peu nuageux", "partly"),
    2: ("Partiellement nuageux", "partly"),
    3: ("Couvert", "cloud"),
    45: ("Brouillard", "fog"),
    48: ("Brouillard givrant", "fog"),
    51: ("Bruine légère", "rain"),
    53: ("Bruine", "rain"),
    55: ("Bruine dense", "rain"),
    56: ("Bruine verglaçante", "rain"),
    57: ("Bruine verglaçante", "rain"),
    61: ("Pluie légère", "rain"),
    63: ("Pluie", "rain"),
    65: ("Pluie forte", "rain"),
    66: ("Pluie verglaçante", "rain"),
    67: ("Pluie verglaçante", "rain"),
    71: ("Neige légère", "snow"),
    73: ("Neige", "snow"),
    75: ("Neige forte", "snow"),
    77: ("Neige en grains", "snow"),
    80: ("Averses légères", "rain"),
    81: ("Averses", "rain"),
    82: ("Averses violentes", "rain"),
    85: ("Averses de neige", "snow"),
    86: ("Averses de neige", "snow"),
    95: ("Orage", "storm"),
    96: ("Orage avec grêle", "storm"),
    99: ("Orage avec grêle", "storm"),
}


class WeatherService:
    def __init__(self, cfg: dict):
        self.enabled = cfg.get("enabled", True)
        self.city = cfg.get("city", "Marseille")
        self.lat = cfg.get("latitude", 43.2965)
        self.lon = cfg.get("longitude", 5.3698)
        self.interval = max(5, int(cfg.get("refresh_minutes", 15))) * 60
        self._lock = threading.Lock()
        self._data = None
        self._stop = threading.Event()
        if self.enabled:
            threading.Thread(target=self._loop, daemon=True,
                             name="weather").start()

    def _loop(self):
        while not self._stop.is_set():
            ok = self._fetch()
            # En cas d'échec (pas encore de réseau...), on réessaie plus vite
            self._stop.wait(self.interval if ok else 120)

    def _fetch(self) -> bool:
        url = ("https://api.open-meteo.com/v1/forecast"
               f"?latitude={self.lat}&longitude={self.lon}"
               "&current=temperature_2m,weather_code"
               "&daily=sunrise,sunset,daylight_duration&timezone=auto")
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            current = data["current"]
            temp = round(float(current["temperature_2m"]))
            code = int(current.get("weather_code", 0))
            label, kind = WMO_CODES.get(code, ("", "cloud"))

            daily = data.get("daily", {})
            sunrise = sunset = daylight = None
            try:
                sunrise = daily["sunrise"][0].split("T")[1][:5]
                sunset = daily["sunset"][0].split("T")[1][:5]
                secs = int(daily["daylight_duration"][0])
                daylight = f"{secs // 3600} h {(secs % 3600) // 60:02d}"
            except (KeyError, IndexError, ValueError):
                pass

            with self._lock:
                self._data = {"city": self.city, "temp": temp,
                              "label": label, "kind": kind,
                              "sunrise": sunrise, "sunset": sunset,
                              "daylight": daylight}
            log.info("Météo %s : %s°C, %s (lever %s, coucher %s)",
                     self.city, temp, label, sunrise, sunset)
            return True
        except Exception as exc:
            log.warning("Météo indisponible : %s", exc)
            return False

    def summary(self):
        """Retourne {city, temp, label, kind} ou None si pas encore de données."""
        with self._lock:
            return dict(self._data) if self._data else None

    def stop(self):
        self._stop.set()
