"""Calendar module: lunar date + Open-Meteo weather and air quality, for the board's Calendar screen.

Pure stdlib. The lunar conversion is the Ho Ngoc Duc algorithm (UTC+7). Weather and air quality
come from Open-Meteo (free, no API key) and are cached so the 5 s poll never hammers the API.

Config (all optional):
  calendar_lat, calendar_lon   weather location, default Ho Chi Minh City
  calendar_place               label on the weather card, default HCMC

Payload block ("cal"):
  "ld": 11, "lm": 10, "ll": 0            lunar day / month / leap flag
  "cc": "Binh Ngo"                        can chi of the lunar year, ASCII
  "rm": 3, "tet": 87                      days to the next full moon (lunar 15th) / to Tet
  "tt": "Tieu tuyet"                      current solar term, ASCII
  "loc": "HCMC", "aq": 85                 weather place, US AQI
  "wt": {"t": 24, "f": 27, "hi": 29, "lo": 22, "h": 78, "r": 40, "c": 3,
         "d": [[c, hi, lo], ...]}         now / feels like / high / low / humidity % / rain %,
                                          icon bucket c (0 clear 1 partly 2 cloudy 3 fog 4 rain 5 storm 6 snow),
                                          next 2 days
"""
from __future__ import annotations

import json
import math
import time
import urllib.request
from datetime import date

TZ = 7.0
PI = math.pi

CAN = ["Giap", "At", "Binh", "Dinh", "Mau", "Ky", "Canh", "Tan", "Nham", "Quy"]
CHI = ["Ty", "Suu", "Dan", "Mao", "Thin", "Ti", "Ngo", "Mui", "Than", "Dau", "Tuat", "Hoi"]
TERMS = [
    "Xuan phan", "Thanh minh", "Coc vu", "Lap ha", "Tieu man", "Mang chung",
    "Ha chi", "Tieu thu", "Dai thu", "Lap thu", "Xu thu", "Bach lo",
    "Thu phan", "Han lo", "Suong giang", "Lap dong", "Tieu tuyet", "Dai tuyet",
    "Dong chi", "Tieu han", "Dai han", "Lap xuan", "Vu thuy", "Kinh trap",
]

WEATHER_TTL_S = 30 * 60
WEATHER_RETRY_S = 5 * 60


def _jd_from_date(dd: int, mm: int, yy: int) -> int:
    a = (14 - mm) // 12
    y = yy + 4800 - a
    m = mm + 12 * a - 3
    jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
    if jd < 2299161:
        jd = dd + (153 * m + 2) // 5 + 365 * y + y // 4 - 32083
    return jd


def _new_moon(k: int) -> float:
    T = k / 1236.85
    T2, T3 = T * T, T * T * T
    dr = PI / 180
    jd1 = 2415020.75933 + 29.53058868 * k + 0.0001178 * T2 - 0.000000155 * T3
    jd1 += 0.00033 * math.sin((166.56 + 132.87 * T - 0.009173 * T2) * dr)
    M = 359.2242 + 29.10535608 * k - 0.0000333 * T2 - 0.00000347 * T3
    Mpr = 306.0253 + 385.81691806 * k + 0.0107306 * T2 + 0.00001236 * T3
    F = 21.2964 + 390.67050646 * k - 0.0016528 * T2 - 0.00000239 * T3
    s = math.sin
    c1 = (0.1734 - 0.000393 * T) * s(M * dr) + 0.0021 * s(2 * dr * M)
    c1 += -0.4068 * s(Mpr * dr) + 0.0161 * s(dr * 2 * Mpr) - 0.0004 * s(dr * 3 * Mpr)
    c1 += 0.0104 * s(dr * 2 * F) - 0.0051 * s(dr * (M + Mpr))
    c1 += -0.0074 * s(dr * (M - Mpr)) + 0.0004 * s(dr * (2 * F + M))
    c1 += -0.0004 * s(dr * (2 * F - M)) - 0.0006 * s(dr * (2 * F + Mpr))
    c1 += 0.0010 * s(dr * (2 * F - Mpr)) + 0.0005 * s(dr * (2 * Mpr + M))
    if T < -11:
        dt = 0.001 + 0.000839 * T + 0.0002261 * T2 - 0.00000845 * T3 - 0.000000081 * T * T3
    else:
        dt = -0.000278 + 0.000265 * T + 0.000262 * T2
    return jd1 + c1 - dt


def _sun_longitude(jdn: float) -> float:
    T = (jdn - 2451545.0) / 36525
    T2 = T * T
    dr = PI / 180
    M = 357.52910 + 35999.05030 * T - 0.0001559 * T2 - 0.00000048 * T * T2
    L0 = 280.46645 + 36000.76983 * T + 0.0003032 * T2
    DL = (1.914600 - 0.004817 * T - 0.000014 * T2) * math.sin(dr * M)
    DL += (0.019993 - 0.000101 * T) * math.sin(dr * 2 * M) + 0.000290 * math.sin(dr * 3 * M)
    L = (L0 + DL) * dr
    return L - PI * 2 * math.floor(L / (PI * 2))


def _sun_sector(day_number: int) -> int:
    return math.floor(_sun_longitude(day_number - 0.5 - TZ / 24.0) / PI * 6)


def _new_moon_day(k: int) -> int:
    return math.floor(_new_moon(k) + 0.5 + TZ / 24.0)


def _lunar_month11(yy: int) -> int:
    off = _jd_from_date(31, 12, yy) - 2415021
    k = math.floor(off / 29.530588853)
    nm = _new_moon_day(k)
    if _sun_sector(nm) >= 9:
        nm = _new_moon_day(k - 1)
    return nm


def _leap_offset(a11: int) -> int:
    k = math.floor((a11 - 2415021.076998695) / 29.530588853 + 0.5)
    i = 1
    arc = _sun_sector(_new_moon_day(k + i))
    while True:
        last = arc
        i += 1
        arc = _sun_sector(_new_moon_day(k + i))
        if not (arc != last and i < 14):
            break
    return i - 1


def solar_to_lunar(dd: int, mm: int, yy: int) -> tuple[int, int, int, int]:
    """Return (lunar day, lunar month, lunar year, leap flag 0/1)."""
    day_number = _jd_from_date(dd, mm, yy)
    k = math.floor((day_number - 2415021.076998695) / 29.530588853)
    month_start = _new_moon_day(k + 1)
    if month_start > day_number:
        month_start = _new_moon_day(k)
    a11 = _lunar_month11(yy)
    b11 = a11
    if a11 >= month_start:
        lunar_year = yy
        a11 = _lunar_month11(yy - 1)
    else:
        lunar_year = yy + 1
        b11 = _lunar_month11(yy + 1)
    lunar_day = day_number - month_start + 1
    diff = (month_start - a11) // 29
    leap = 0
    lunar_month = diff + 11
    if b11 - a11 > 365:
        leap_diff = _leap_offset(a11)
        if diff >= leap_diff:
            lunar_month = diff + 10
            if diff == leap_diff:
                leap = 1
    if lunar_month > 12:
        lunar_month -= 12
    if lunar_month >= 11 and diff < 4:
        lunar_year -= 1
    return lunar_day, lunar_month, lunar_year, leap


def _days_until(d: date, pred, limit: int = 400) -> int:
    """Days from d (0 = today) to the first day whose lunar (day, month) satisfies pred."""
    for i in range(limit):
        x = date.fromordinal(d.toordinal() + i)
        ld, lm, _y, _l = solar_to_lunar(x.day, x.month, x.year)
        if pred(ld, lm):
            return i
    return -1


_count_cache: dict = {"day": None, "rm": -1, "tt": -1}


def lunar_counts(d: date) -> tuple[int, int]:
    """(days to the next full moon = lunar 15th, days to the next Tet = lunar 1/1), cached per day."""
    c = _count_cache
    if c["day"] != d:
        c["rm"] = _days_until(d, lambda ld, lm: ld == 15)
        c["tt"] = _days_until(d, lambda ld, lm: ld == 1 and lm == 1)
        c["day"] = d
    return c["rm"], c["tt"]


def lunar_info(d: date) -> dict:
    day, month, year, leap = solar_to_lunar(d.day, d.month, d.year)
    jd = _jd_from_date(d.day, d.month, d.year)
    sector = math.floor(_sun_longitude(jd - 0.5 - TZ / 24.0) / PI * 12) % 24
    return {
        "ld": day, "lm": month, "ll": leap,
        "cc": f"{CAN[(year + 6) % 10]} {CHI[(year + 8) % 12]}",
        "tt": TERMS[sector],
    }


# ---- weather ---------------------------------------------------------------

def _bucket(wmo: int) -> int:
    """Collapse WMO codes into 7 icons: 0 clear, 1 partly cloudy, 2 cloudy, 3 fog, 4 rain, 5 storm, 6 snow."""
    if wmo == 0:
        return 0
    if wmo in (1, 2):
        return 1
    if wmo == 3:
        return 2
    if wmo in (45, 48):
        return 3
    if wmo in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        return 4
    if wmo in (95, 96, 99):
        return 5
    if wmo in (71, 73, 75, 77, 85, 86):
        return 6
    return 2


_weather_cache: dict = {"at": 0.0, "ok_at": 0.0, "data": None, "key": None}


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "clawticker-daemon"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode("utf-8"))


def _fetch_weather(lat: float, lon: float) -> dict:
    raw = _get_json(
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}&timezone=auto&forecast_days=4"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code"
        "&hourly=precipitation_probability"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
    cur, daily = raw["current"], raw["daily"]
    days = [[_bucket(int(daily["weather_code"][i])), round(daily["temperature_2m_max"][i]),
             round(daily["temperature_2m_min"][i])] for i in range(1, min(3, len(daily["time"])))]
    aq = None
    try:   # air quality is optional, weather still goes out without it
        v = _get_json("https://air-quality-api.open-meteo.com/v1/air-quality"
                      f"?latitude={lat}&longitude={lon}&timezone=auto&current=us_aqi")["current"].get("us_aqi")
        aq = None if v is None else round(v)
    except Exception:
        pass
    return {
        "aq": aq,
        "t": round(cur["temperature_2m"]),
        "f": round(cur["apparent_temperature"]),
        "h": round(cur["relative_humidity_2m"]),
        "c": _bucket(int(cur["weather_code"])),
        "hi": round(daily["temperature_2m_max"][0]),
        "lo": round(daily["temperature_2m_min"][0]),
        "r": int(daily["precipitation_probability_max"][0] or 0),
        "d": days,
    }


def get_weather(lat: float, lon: float):
    """Cached weather; keeps serving the last good reading if a refresh fails."""
    now = time.time()
    c = _weather_cache
    key = (lat, lon)
    if c["key"] != key:
        c.update(at=0.0, ok_at=0.0, data=None, key=key)
    ttl = WEATHER_TTL_S if c["data"] else WEATHER_RETRY_S
    if now - c["at"] < ttl:
        return c["data"]
    c["at"] = now
    try:
        c["data"] = _fetch_weather(lat, lon)
        c["ok_at"] = now
    except Exception:
        pass   # stale reading (or None) stays, retried after WEATHER_RETRY_S
    if c["data"] and now - c["ok_at"] > 3 * 3600:   # older than 3 h is worse than nothing on a desk display
        c["data"] = None
    return c["data"]


def location(cfg) -> tuple[float, float]:
    try:
        return float(cfg.get("calendar_lat") or 10.78), float(cfg.get("calendar_lon") or 106.70)
    except ValueError:
        return 10.78, 106.70


def build_block(cfg, today: date | None = None) -> dict:
    today = today or date.today()
    cal = lunar_info(today)
    cal["rm"], cal["tet"] = lunar_counts(today)
    cal["loc"] = (cfg.get("calendar_place") or "HCMC")[:24]
    wt = get_weather(*location(cfg))
    if wt:
        wt = dict(wt)   # the cache is shared across requests, never mutate it
        aq = wt.pop("aq", None)
        if aq is not None:
            cal["aq"] = aq
        cal["wt"] = wt
    return cal


def add_fields(payload: dict, cfg) -> None:
    try:
        payload["cal"] = build_block(cfg)
    except Exception as e:
        print("calendar module error:", type(e).__name__, e)
