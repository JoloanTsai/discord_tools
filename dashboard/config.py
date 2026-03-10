"""
Dashboard configuration.
To add a new language, simply append it to SUPPORTED_LANGUAGES.
The frontend reads this list dynamically from /api/config.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

# ── Language support ──────────────────────────────────────────────────────────
# Add new entries here; format: {"code": "...", "label": "..."}
SUPPORTED_LANGUAGES: list[dict] = [
    {"code": "zh-TW", "label": "繁體中文"},
    # {"code": "zh-CN", "label": "简体中文"},
    # {"code": "en",    "label": "English"},
    # {"code": "ja",    "label": "日本語"},
]

# ── UTC range ─────────────────────────────────────────────────────────────────
UTC_MIN: int = -12
UTC_MAX: int = 14
UTC_DEFAULT: int = 8

# ── Default channel settings ──────────────────────────────────────────────────
DEFAULT_CHANNEL_SETTINGS: dict = {
    "utc_offset": UTC_DEFAULT,
    "language": SUPPORTED_LANGUAGES[0]["code"],
}

# ── OAuth2 / server settings (fill these in env_settings.py) ─────────────────
try:
    from env_settings import (
        DISCORD_CLIENT_ID,
        DISCORD_CLIENT_SECRET,
        DASHBOARD_SECRET_KEY,
        DASHBOARD_HOST,
        DASHBOARD_PORT,
    )
except ImportError:
    DISCORD_CLIENT_ID     = "YOUR_CLIENT_ID"
    DISCORD_CLIENT_SECRET = "YOUR_CLIENT_SECRET"
    DASHBOARD_SECRET_KEY  = "change-me-to-random-secret"
    DASHBOARD_HOST        = "http://localhost:8080"
    DASHBOARD_PORT        = 8080

DISCORD_REDIRECT_URI = f"{DASHBOARD_HOST}/callback"
DISCORD_API_BASE     = "https://discord.com/api/v10"
DISCORD_OAUTH_URL    = "https://discord.com/api/oauth2/authorize"
DISCORD_TOKEN_URL    = "https://discord.com/api/oauth2/token"
