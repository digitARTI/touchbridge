"""Widgets that read from the internet. Only these fixed services are ever contacted."""
from __future__ import annotations
import json
import time
import urllib.request
import xml.etree.ElementTree as ElementTree
from urllib.parse import urlencode

GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"
AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"
RATES = "https://api.frankfurter.app/latest"
FEEDS = {
    "ansa": "https://www.ansa.it/sito/ansait_rss.xml",
    "rainews": "https://www.rainews.it/rss/tutti",
    "bbc": "https://feeds.bbci.co.uk/news/world/rss.xml",
}
CURRENCIES = ("EUR", "USD", "GBP", "CHF", "JPY", "CNY", "CAD", "AUD")
# WMO weather codes -> words
SKY = {0: "sereno", 1: "quasi sereno", 2: "poco nuvoloso", 3: "coperto", 45: "nebbia", 48: "nebbia gelata",
       51: "pioviggine leggera", 53: "pioviggine", 55: "pioviggine fitta", 56: "pioviggine gelata",
       57: "pioviggine gelata", 61: "pioggia leggera", 63: "pioggia", 65: "pioggia forte",
       66: "pioggia gelata", 67: "pioggia gelata", 71: "neve leggera", 73: "neve", 75: "neve forte",
       77: "nevischio", 80: "rovesci leggeri", 81: "rovesci", 82: "rovesci violenti",
       85: "rovesci di neve", 86: "rovesci di neve", 95: "temporale", 96: "temporale con grandine",
       99: "temporale con grandine"}


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Touchbridge"})
    with urllib.request.urlopen(request, timeout=8) as response:
        return response.read(2_000_000)


def air_quality(index: float) -> str:
    """The words of the European Air Quality Index."""
    for limit, word in ((20, "buona"), (40, "discreta"), (60, "media"), (80, "scarsa"), (100, "molto scarsa")):
        if index <= limit:
            return word
    return "pessima"


def titles(feed: bytes, most: int = 8) -> list:
    found = []
    for element in ElementTree.fromstring(feed).iter():
        if element.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
            continue
        for child in element:
            if child.tag.rsplit("}", 1)[-1] == "title" and child.text:
                found.append(" ".join(child.text.split()))
        if len(found) >= most:
            break
    return found[:most]


class NetWidgets:
    def __init__(self, fetch=_fetch, clock=time.monotonic):
        self.fetch, self.clock = fetch, clock
        self.cache: dict = {}  # url -> (time, bytes): several widgets share one answer

    def _get(self, url: str, **query) -> bytes:
        if query:
            url += "?" + urlencode(query)
        kept = self.cache.get(url)
        if kept and self.clock() - kept[0] < 300:
            return kept[1]
        answer = self.fetch(url)
        if len(self.cache) > 50:
            self.cache.clear()
        self.cache[url] = (self.clock(), answer)
        return answer

    def _place(self, args: dict):
        city = args.get("city")
        if not isinstance(city, str) or not city.strip() or len(city) > 80:
            raise ValueError("Scrivi il nome di una città")
        found = json.loads(self._get(GEOCODING, name=city.strip(), count=1, language="it")).get("results")
        if not found:
            raise ValueError("Città non trovata")
        best = found[0]
        name = ", ".join(filter(None, (best.get("name"), best.get("country"))))
        return name, {"latitude": best["latitude"], "longitude": best["longitude"], "timezone": "auto"}

    def weather(self, args):
        name, where = self._place(args)
        now = json.loads(self._get(
            FORECAST, current="temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
            **where))["current"]
        return {"place": name, "temperature": now["temperature_2m"], "feels": now["apparent_temperature"],
                "humidity": now["relative_humidity_2m"], "wind": now["wind_speed_10m"],
                "sky": SKY.get(now["weather_code"], "tempo incerto")}

    def _days(self, where) -> dict:
        return json.loads(self._get(
            FORECAST, daily="weather_code,temperature_2m_max,temperature_2m_min,"
                            "precipitation_probability_max,sunrise,sunset", **where))["daily"]

    def forecast(self, args):
        name, where = self._place(args)
        daily = self._days(where)
        return {"place": name, "days": [
            {"date": date, "sky": SKY.get(code, "tempo incerto"), "max": high, "min": low, "rain": rain}
            for date, code, high, low, rain in zip(
                daily["time"], daily["weather_code"], daily["temperature_2m_max"],
                daily["temperature_2m_min"], daily["precipitation_probability_max"])]}

    def sun(self, args):
        name, where = self._place(args)
        daily = self._days(where)
        return {"place": name, "sunrise": daily["sunrise"][0][-5:], "sunset": daily["sunset"][0][-5:]}

    def air(self, args):
        name, where = self._place(args)
        now = json.loads(self._get(AIR, current="european_aqi,pm10,pm2_5", **where))["current"]
        return {"place": name, "index": round(now["european_aqi"]), "quality": air_quality(now["european_aqi"]),
                "pm10": now["pm10"], "pm25": now["pm2_5"]}

    def news(self, args):
        url = FEEDS.get(args.get("source"))
        if not url:
            raise ValueError("Fonte sconosciuta")
        return {"titles": titles(self._get(url))}

    def rates(self, args):
        base = args.get("base")
        if base not in CURRENCIES:
            raise ValueError("Valuta sconosciuta")
        answer = json.loads(self._get(RATES, base=base))
        rates = {code: answer["rates"][code] for code in CURRENCIES if code in answer["rates"]}
        rates[base] = 1
        return {"date": answer["date"], "rates": rates}
