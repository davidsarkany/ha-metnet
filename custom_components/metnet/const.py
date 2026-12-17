"""Constants for the metnet.hu integration."""

from datetime import timedelta

DOMAIN = "metnet"

CONF_STATION_ID = "station_id"
CONF_STATION_NAME = "station_name"
CONF_SCAN_INTERVAL = "scan_interval"

# Stations report roughly every 10 minutes; do not hammer the site.
DEFAULT_SCAN_INTERVAL = timedelta(minutes=10)
MIN_SCAN_INTERVAL_MINUTES = 5
MAX_SCAN_INTERVAL_MINUTES = 120

ATTRIBUTION = "Adatforrás: metnet.hu"
