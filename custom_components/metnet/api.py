"""Client for the metnet.hu online weather stations.

This module has no Home Assistant dependency, so it can be reused by other
tools (for example a later historical backfill script). It only needs aiohttp.

metnet.hu has no public JSON API: the data is rendered into HTML. We parse
two pages:

* ``/online-allomasok`` (+ ``/online-allomasok/tovabbi-sorok?tol=N``): the
  table of every station with its latest measurement. Used to list stations.
* ``/online-allomasok/allomas/<id>``: one station's page with the current
  conditions card. Used for polling a single station.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import aiohttp

BASE_URL = "https://www.metnet.hu"
STATION_LIST_PATH = "/online-allomasok"
STATION_LIST_MORE_PATH = "/online-allomasok/tovabbi-sorok"
STATION_PATH = "/online-allomasok/allomas/{station_id}"

USER_AGENT = (
    "HomeAssistant-metnet/0.1 (+https://github.com/enolikingdev/ha-metnet)"
)
TIMEOUT = aiohttp.ClientTimeout(total=30)
LOCAL_TZ = ZoneInfo("Europe/Budapest")

COMPASS_HU = {
    "É": 0.0, "ÉÉK": 22.5, "ÉK": 45.0, "KÉK": 67.5, "K": 90.0, "KDK": 112.5,
    "DK": 135.0, "DDK": 157.5, "D": 180.0, "DDNY": 202.5, "DNY": 225.0,
    "NYDNY": 247.5, "NY": 270.0, "NYÉNY": 292.5, "ÉNY": 315.0, "ÉÉNY": 337.5,
}


class MetnetError(Exception):
    """Base error."""


class MetnetConnectionError(MetnetError):
    """The site could not be reached."""


class MetnetParseError(MetnetError):
    """The page did not look like we expected (site layout changed?)."""


@dataclass(slots=True)
class Station:
    """A station as listed on metnet.hu."""

    id: int
    name: str
    slug: str | None = None

    @property
    def url(self) -> str:
        if self.slug:
            return f"{BASE_URL}{STATION_PATH.format(station_id=self.slug)}"
        return f"{BASE_URL}{STATION_PATH.format(station_id=self.id)}"


@dataclass(slots=True)
class Observation:
    """Current conditions of one station."""

    station_id: int
    name: str | None = None
    updated: datetime | None = None
    online: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    elevation: float | None = None
    owner: str | None = None
    temperature: float | None = None
    apparent_temperature: float | None = None
    dew_point: float | None = None
    humidity: float | None = None
    pressure: float | None = None
    wind_speed: float | None = None
    wind_gust: float | None = None
    wind_bearing: float | None = None
    wind_direction: str | None = None
    precipitation_1h: float | None = None
    precipitation_24h: float | None = None
    extra: dict[str, str] = field(default_factory=dict)


_NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")
_TAG_RE = re.compile(r"<[^>]+>")


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", fragment))).strip()


def parse_number(value: str | None) -> float | None:
    """Parse '0.4 °C', '-0,3', '99 %', '–' -> float or None."""
    if not value:
        return None
    match = _NUM_RE.search(value)
    if not match:
        return None
    return float(match.group(0).replace(",", "."))


def parse_station_page(station_id: int, page: str) -> Observation:
    """Parse a station page into an Observation."""
    obs = Observation(station_id=station_id)

    if m := re.search(r'<h1 class="page-heading">(.*?)</h1>', page, re.S):
        obs.name = _text(m.group(1))

    if "now-card" not in page:
        raise MetnetParseError(f"Station {station_id}: no current-conditions card")

    if m := re.search(r'class="station-status ([^"]*)"(.*?)</span>\s*</div>', page, re.S):
        obs.online = "is-online" in m.group(1)
        if t := re.search(r"(\d{4})\.(\d{2})\.(\d{2})\.\s+(\d{1,2}):(\d{2})", m.group(2)):
            y, mo, d, h, mi = (int(x) for x in t.groups())
            obs.updated = datetime(y, mo, d, h, mi, tzinfo=LOCAL_TZ).astimezone(timezone.utc)

    if m := re.search(r'<p class="station-meta">(.*?)</p>', page, re.S):
        meta = _text(m.group(1))
        if c := re.search(r"(-?\d+(?:\.\d+)?)° É,\s*(-?\d+(?:\.\d+)?)° K", meta):
            obs.latitude, obs.longitude = float(c.group(1)), float(c.group(2))
        if e := re.search(r"(-?\d+(?:\.\d+)?) m tszf", meta):
            obs.elevation = float(e.group(1))
        if o := re.search(r"Tulajdonos:\s*(.+)$", meta):
            obs.owner = o.group(1).strip()

    if m := re.search(r'class="now-value">\s*(-?\d+(?:[.,]\d+)?)', page):
        obs.temperature = parse_number(m.group(1))
    if m := re.search(r'<span class="now-feels">(.*?)</span>', page, re.S):
        obs.apparent_temperature = parse_number(_text(m.group(1)))

    if m := re.search(r'<div class="now-wind-text">(.*?)</div>', page, re.S):
        block = m.group(1)
        if s := re.search(r"<strong>(.*?)</strong>", block, re.S):
            nums = _NUM_RE.findall(_text(s.group(1)))
            if nums:
                obs.wind_speed = float(nums[0].replace(",", "."))
            if len(nums) > 1:
                obs.wind_gust = float(nums[1].replace(",", "."))
        if d := re.search(r'<span class="now-dir">(.*?)</span>', block, re.S):
            dir_text = _text(d.group(1))
            if b := re.search(r"\((\d+(?:\.\d+)?)°\)", dir_text):
                obs.wind_bearing = float(b.group(1))
            obs.wind_direction = dir_text.split("(")[0].strip() or None
            if obs.wind_bearing is None and obs.wind_direction in COMPASS_HU:
                obs.wind_bearing = COMPASS_HU[obs.wind_direction]

    if m := re.search(r'<dl class="now-grid">(.*?)</dl>', page, re.S):
        for dt, dd in re.findall(r"<dt>(.*?)</dt>\s*<dd>(.*?)</dd>", m.group(1), re.S):
            label, value = _text(dt), _text(dd)
            obs.extra[label] = value
            key = label.lower()
            if key.startswith("harmatpont"):
                obs.dew_point = parse_number(value)
            elif key.startswith("páratartalom"):
                obs.humidity = parse_number(value)
            elif key.startswith("légnyomás"):
                obs.pressure = parse_number(value)
            elif key.startswith("csapadék 1"):
                obs.precipitation_1h = parse_number(value)
            elif key.startswith("csapadék 24"):
                obs.precipitation_24h = parse_number(value)

    return obs


_ROW_RE = re.compile(
    r'<tr data-name="([^"]*)" data-station-id="(\d+)">\s*<td class="station-name">\s*'
    r'<a href="/online-allomasok/allomas/([^"]+)"',
    re.S,
)


def parse_station_rows(page: str) -> list[Station]:
    """Parse station rows from the station table (or its continuation)."""
    return [
        Station(id=int(sid), name=html.unescape(name), slug=slug)
        for name, sid, slug in _ROW_RE.findall(page)
    ]


class MetnetClient:
    """Async client. Pass in a shared aiohttp session."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _get(self, path: str, params: dict | None = None) -> str:
        try:
            async with self._session.get(
                f"{BASE_URL}{path}",
                params=params,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "hu"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status == 404:
                    raise MetnetParseError(f"Not found: {path}")
                resp.raise_for_status()
                return await resp.text()
        except aiohttp.ClientResponseError as err:
            raise MetnetConnectionError(f"HTTP {err.status} for {path}") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MetnetConnectionError(f"Error fetching {path}: {err}") from err

    async def async_get_stations(self) -> list[Station]:
        """Return every listed station (first page + lazily loaded rest)."""
        first = await self._get(STATION_LIST_PATH)
        stations = parse_station_rows(first)
        if not stations:
            raise MetnetParseError("No stations found on the station list page")
        if m := re.search(r'data-rest-rows="[^"]*\?tol=(\d+)"', first):
            rest = await self._get(STATION_LIST_MORE_PATH, {"tol": m.group(1)})
            stations.extend(parse_station_rows(rest))
        unique = {s.id: s for s in stations}
        return sorted(unique.values(), key=lambda s: s.name.casefold())

    async def async_get_observation(self, station_id: int) -> Observation:
        """Fetch the current conditions of one station."""
        page = await self._get(STATION_PATH.format(station_id=station_id))
        return parse_station_page(station_id, page)
