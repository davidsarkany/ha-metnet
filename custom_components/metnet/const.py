"""Constants for the MetNet.hu integration."""

from datetime import timedelta

DOMAIN = "metnet"

CONF_PLACE = "place"
CONF_REGION = "region"
CONF_SCAN_INTERVAL = "scan_interval"

# MetNet asks for at most one query per minute (all places together; this is
# enforced by a shared rate limiter). The API caches answers for 5 minutes.
DEFAULT_SCAN_INTERVAL = timedelta(minutes=2)
MIN_SCAN_INTERVAL_MINUTES = 2
MAX_SCAN_INTERVAL_MINUTES = 120

ATTRIBUTION = "Forrás: MetNet.hu (https://www.metnet.hu/)"

DATA_LIMITER = "limiter"
