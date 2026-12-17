# MetNet online stations for Home Assistant

Custom integration that brings the current measurements of
[metnet.hu online weather stations](https://www.metnet.hu/online-allomasok)
into Home Assistant. Pick any number of stations; each one becomes a device
with these sensors (a value stays *unknown* when the station does not measure it):

| Sensor | Unit |
| --- | --- |
| Temperature, dew point, apparent temperature | °C |
| Humidity | % |
| Pressure | hPa |
| Wind speed, wind gust | km/h |
| Wind bearing | ° |
| Precipitation (1 h, 24 h) | mm |
| Last update | timestamp |

## Installation

### HACS (custom repository)

1. HACS → ⋮ → *Custom repositories* → add `https://github.com/enolikingdev/ha-metnet`, type *Integration*.
2. Install **MetNet online stations**, then restart Home Assistant.

### Manual

Copy `custom_components/metnet` into your `config/custom_components/` folder and restart.

## Configuration

*Settings → Devices & services → Add integration → MetNet online stations.*
Choose stations from the list (search by name), or type a station ID / paste its
metnet.hu URL, for example `https://www.metnet.hu/online-allomasok/allomas/487-m6-autopalya-34-km`.
Add the integration again any time to add more stations.

Each station is polled every 10 minutes by default; change it in the station's
*Configure* dialog (5–120 minutes).

## How it works

metnet.hu has no public API, so the integration reads the public station page
(one request per station per interval) and parses the *current conditions* card.
If metnet.hu changes its page layout, the sensors become unavailable until the
parser is updated: please open an issue.

`custom_components/metnet/api.py` has no Home Assistant dependency (only `aiohttp`),
so it can be reused by other tools.

Data © metnet.hu and the station owners. This project is not affiliated with MetNet.
