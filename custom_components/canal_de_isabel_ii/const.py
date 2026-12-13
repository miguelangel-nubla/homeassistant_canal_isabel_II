"""Constants for the Canal de Isabel II integration."""
from datetime import timedelta

DOMAIN = "canal_de_isabel_ii"

# The account of the virtual office. The session helper logs in with it.
CONF_DOCUMENT = "document"
CONF_PASSWORD = "password"
CONF_PROFILE = "profile"
# When the credentials were last entered. Entering them again, even the
# same ones, tells the helper to try a login it had given up on.
CONF_CREDENTIALS_SET_AT = "credentials_set_at"
# The profiles of the portal's login form.
PROFILES = ["particular", "empresa", "administrador", "entidad_publica"]
DEFAULT_PROFILE = "particular"

# The portal session the helper delivered last, and when.
CONF_JSESSIONID = "jsessionid"
CONF_SESSION_SET_AT = "session_set_at"

# Set once the long first download has been imported.
CONF_HISTORY_IMPORTED = "history_imported"
# The contracts whose consumption has been imported.
CONF_CONTRACTS = "contracts"

# Options: the estimate of what the water costs (tariff.py). Off unless
# turned on.
CONF_COST = "cost"
CONF_METER_MM = "meter_mm"
CONF_DWELLINGS = "dwellings"
CONF_SUPPLEMENT = "supplement_per_m3"
CONF_VAT = "vat_percent"
# The services Canal provides where the supply is (tariff.SERVICES).
CONF_SERVICES = "services"
# Discounts (tariff.TariffSettings). The options use the names of its fields.
CONF_LARGE_FAMILY = "large_family"
CONF_SOCIAL_EXEMPTION = "social_exemption"
CONF_WIDOW_PENSION = "widow_pension"
CONF_SQUATTED = "squatted"
CONF_WILDFIRE = "wildfire"
# The key (TariffSettings.key) of the settings and prices the stored costs
# were worked out with. Any other key works them out again.
CONF_COST_BUILT = "cost_built"
# The billing periods of the bills, by contract: {contract: [[start, end],
# ...]} in ISO dates. Read from the portal while the cost is estimated.
CONF_BILLING_PERIODS = "billing_periods"

# Days of hourly data requested: the whole year the first time, then a
# window wide enough to cover a long outage and readings published late.
# The portal answers a full year in a single request (checked 2026-11).
HISTORY_DAYS = 365
REFRESH_DAYS = 30

# How often the data is fetched, and how soon again after a fetch that failed
# for a reason other than the session. The portal publishes each day's data
# with half a day to a day of delay, so there is nothing to gain from more.
REFRESH_INTERVAL = timedelta(hours=12)
RETRY_INTERVAL = timedelta(minutes=10)

# A session is wanted and no helper has asked for work in this long: the
# helper is not installed, not running or cannot reach Home Assistant.
HELPER_TIMEOUT = timedelta(minutes=10)
HELPER_WATCH_INTERVAL = timedelta(minutes=5)

# The services the session helper works with.
SERVICE_SESSION_REQUEST = "session_request"
SERVICE_SET_SESSION = "set_session"
SERVICE_REPORT_LOGIN = "report_login"

# How a login the helper could not complete ended.
LOGIN_REFUSED = "refused"      # the portal did not accept the credentials
LOGIN_CHALLENGE = "challenge"  # the captcha wants a person
LOGIN_FAILED = "failed"        # the portal did not answer as expected
LOGIN_RESULTS = [LOGIN_REFUSED, LOGIN_CHALLENGE, LOGIN_FAILED]

ISSUE_HELPER_MISSING = "helper_missing"
ISSUE_LOGIN = "login_needs_a_person"

SESSION_OK = "ok"
SESSION_EXPIRED = "expired"
SESSION_ERROR = "error"

DEFAULT_NAME = "Canal de Isabel II"
HELPER_DOCS_URL = (
    "https://github.com/miguelangel-nubla/homeassistant_canal_isabel_II"
    "/blob/main/canal-session-helper/DOCS.md"
)

BASE_URL = "https://oficinavirtual.canaldeisabelsegunda.es"
CONSUMPTION_URL = f"{BASE_URL}/group/ovir/consumo"
# The list of bills, whose CSV export gives the billing periods.
BILLS_URL = f"{BASE_URL}/group/ovir/facturas-y-consumo"
