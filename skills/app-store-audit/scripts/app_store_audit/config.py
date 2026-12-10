"""Configuration.

Lives outside any repository: ~/.config/app-store-audit/config.json (override with APP_STORE_AUDIT_CONFIG),
and/or environment variables. Data and reports go to ~/.local/share/app-store-audit (override with
"data_dir" or APP_STORE_AUDIT_DATA). Nothing here is ever written into the skill folder.
"""
from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, field
from typing import Dict, List, Optional

DEFAULT_CONFIG = "~/.config/app-store-audit/config.json"
DEFAULT_DATA = "~/.local/share/app-store-audit"
DEFAULT_KEY_DIR = "~/.appstoreconnect/private_keys"

# environment variable -> config key (environment wins over the file)
ENV_KEYS = {
    "ASC_ISSUER_ID": "issuer_id",
    "ASC_KEY_ID": "key_id",
    "ASC_KEY_PATH": "key_path",
    "ASC_REPORTS_KEY_ID": "reports_key_id",
    "ASC_REPORTS_KEY_PATH": "reports_key_path",
    "ASC_VENDOR_NUMBER": "vendor_number",
    "APP_STORE_AUDIT_DATA": "data_dir",
}

DEFAULT_RATING_STOREFRONTS = ["us", "gb", "ca", "au", "fr", "de", "it", "es", "nl", "br", "mx", "jp", "kr"]

TEMPLATE = {
    "issuer_id": "00000000-0000-0000-0000-000000000000",
    "key_id": "ABCDE12345",
    "key_path": "~/.appstoreconnect/private_keys/AuthKey_ABCDE12345.p8",
    "reports_key_id": None,
    "reports_key_path": None,
    "vendor_number": "80000000",
    "data_dir": DEFAULT_DATA,
    "sales_days": 90,
    "min_sample": 20,
    "provisional_days": 2,
    "cohort_days": 30,
    "apps": [
        {
            "app_id": "1234567890",
            "name": "My App",
            "keywords": {"us": ["photo cleaner", "swipe photos"], "fr": ["trier photos"]},
            "rating_storefronts": ["us", "gb", "fr", "de"],
        }
    ],
}


class ConfigError(Exception):
    pass


@dataclass
class App:
    app_id: str
    name: str = ""
    keywords: Dict[str, List[str]] = field(default_factory=dict)
    rating_storefronts: List[str] = field(default_factory=list)
    analytics_request_id: Optional[str] = None

    @property
    def label(self) -> str:
        return f"{self.name} ({self.app_id})" if self.name else self.app_id


@dataclass
class Config:
    path: str
    issuer_id: Optional[str]
    key_id: Optional[str]
    key_path: Optional[str]
    reports_key_id: Optional[str]
    reports_key_path: Optional[str]
    vendor_number: Optional[str]
    data_dir: str
    apps: List[App]
    sales_days: int = 90
    min_sample: int = 20
    provisional_days: int = 2
    cohort_days: int = 30
    itunes_delay: float = 1.0
    file_found: bool = True

    # ---------------------------------------------------------------- keys
    def key(self, kind: str = "default"):
        """(key_id, key_path) for "default" calls or for "reports" (Sales + Analytics Reports).
        The reports key falls back to the default key when none is configured."""
        if kind == "reports" and self.reports_key_id:
            return self.reports_key_id, _key_path(self.reports_key_id, self.reports_key_path)
        if not self.key_id:
            return None, None
        return self.key_id, _key_path(self.key_id, self.key_path)

    # ---------------------------------------------------------------- paths
    def app_dir(self, app_id: str) -> str:
        return os.path.join(self.data_dir, str(app_id))

    def sales_dir(self) -> str:
        return os.path.join(self.data_dir, "_sales", str(self.vendor_number or "unknown"))

    def find_app(self, wanted: Optional[str]) -> List[App]:
        if not self.apps:
            raise ConfigError("no app configured: add {\"app_id\": ...} to \"apps\" in the config, or set ASC_APP_ID "
                              "(run `setup` to list the apps your key can see)")
        if not wanted:
            return list(self.apps)
        wanted = wanted.strip()
        hits = [a for a in self.apps if a.app_id == wanted or a.name.lower() == wanted.lower()]
        if not hits:
            raise ConfigError(f"app '{wanted}' is not in the config (known: {', '.join(a.label for a in self.apps) or 'none'})")
        return hits


def _key_path(key_id: str, explicit: Optional[str]) -> str:
    if explicit:
        return os.path.expanduser(explicit)
    return os.path.expanduser(os.path.join(DEFAULT_KEY_DIR, f"AuthKey_{key_id}.p8"))


def config_path(env=None) -> str:
    env = os.environ if env is None else env
    return os.path.expanduser(env.get("APP_STORE_AUDIT_CONFIG") or DEFAULT_CONFIG)


def load(path: Optional[str] = None, env=None) -> Config:
    env = os.environ if env is None else env
    path = os.path.expanduser(path or config_path(env))
    raw = {}
    found = os.path.exists(path)
    if found:
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError) as error:
            raise ConfigError(f"cannot read {path}: {error}")
    for var, key in ENV_KEYS.items():
        if env.get(var):
            raw[key] = env[var]

    apps = []
    for item in raw.get("apps") or []:
        if not item.get("app_id"):
            raise ConfigError("every entry of 'apps' needs an 'app_id' (the numeric Apple ID of the app)")
        apps.append(App(app_id=str(item["app_id"]).strip(), name=item.get("name") or "",
                        keywords={k.lower(): list(v) for k, v in (item.get("keywords") or {}).items()},
                        rating_storefronts=[s.lower() for s in item.get("rating_storefronts") or []],
                        analytics_request_id=item.get("analytics_request_id")))
    if env.get("ASC_APP_ID"):
        known = {a.app_id for a in apps}
        for app_id in env["ASC_APP_ID"].split(","):
            if app_id.strip() and app_id.strip() not in known:
                apps.append(App(app_id=app_id.strip()))

    def as_int(key, default):
        try:
            return int(raw.get(key, default))
        except (TypeError, ValueError):
            raise ConfigError(f"'{key}' must be a number")

    return Config(
        path=path,
        issuer_id=_clean(raw.get("issuer_id")),
        key_id=_clean(raw.get("key_id")),
        key_path=_clean(raw.get("key_path")),
        reports_key_id=_clean(raw.get("reports_key_id")),
        reports_key_path=_clean(raw.get("reports_key_path")),
        vendor_number=_clean(raw.get("vendor_number")),
        data_dir=os.path.expanduser(raw.get("data_dir") or DEFAULT_DATA),
        apps=apps,
        sales_days=max(1, min(365, as_int("sales_days", 90))),
        min_sample=max(1, as_int("min_sample", 20)),
        provisional_days=max(0, as_int("provisional_days", 2)),
        cohort_days=max(7, as_int("cohort_days", 30)),
        itunes_delay=float(raw.get("itunes_delay", 1.0)),
        file_found=found,
    )


def _clean(value):
    if value is None:
        return None
    value = str(value).strip()
    return value or None


def write_template(path: Optional[str] = None) -> str:
    """Write a config template (no secrets) with owner-only permissions. Never overwrites."""
    path = os.path.expanduser(path or config_path())
    if os.path.exists(path):
        raise ConfigError(f"{path} already exists; edit it instead")
    folder, missing = os.path.dirname(path), []
    while folder and not os.path.isdir(folder):
        missing.append(folder)
        folder = os.path.dirname(folder)
    for item in reversed(missing):
        os.mkdir(item, 0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(TEMPLATE, f, indent=2)
        f.write("\n")
    return path


def loose_permissions(path: str) -> bool:
    """True when group or others can read the file (a .p8 key or the config should be 600)."""
    try:
        return bool(os.stat(path).st_mode & (stat.S_IRWXG | stat.S_IRWXO))
    except OSError:
        return False


def mask(value: Optional[str], keep: int = 3) -> str:
    """Show only the end of an identifier in terminal output."""
    if not value:
        return "(not set)"
    value = str(value)
    return "…" + value[-keep:] if len(value) > keep else value
