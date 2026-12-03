"""Caminhos e configurações locais do aplicativo."""
from pathlib import Path

APP_DIR = Path.home() / '.local/share/streambox'
FAV_FILE = APP_DIR / 'favorites.json'
CACHE_DIR = APP_DIR / 'covers'
HISTORY_FILE = APP_DIR / 'history.json'
ACCOUNTS_FILE = APP_DIR / 'accounts.json'
PREFERENCES_FILE = APP_DIR / 'preferences.json'
PROFILES_FILE = APP_DIR / 'profiles.json'
PROFILE_DATA_DIR = APP_DIR / 'profiles'
KEYRING_SERVICE = 'streambox-iptv'
