#!/usr/bin/env python3
"""MG Smart Suite Home Assistant add-on installer & updater."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import signal
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import yaml

HA_CONFIG_DIR = Path(os.environ.get("HA_CONFIG_DIR", "/homeassistant"))
OPTIONS_FILE = Path(os.environ.get("ADDON_OPTIONS_FILE", "/data/options.json"))
BUNDLE_DIR = Path(os.environ.get("BUNDLE_DIR", "/bundle"))
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
SUPERVISOR_CORE_API = "http://supervisor/core/api"

_STOP_REQUESTED = False


def _handle_signal(signum: int, _frame: Any) -> None:
    global _STOP_REQUESTED
    _STOP_REQUESTED = True
    log(f"Received signal {signum}, shutting down.")


def log(msg: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def load_options() -> dict[str, Any]:
    if not OPTIONS_FILE.exists():
        return {}
    return json.loads(OPTIONS_FILE.read_text(encoding="utf-8"))


def detect_mg_prefix(config_dir: Path) -> str | None:
    """Auto-detect the mg_saic entity prefix from Home Assistant's entity registry."""
    reg_file = config_dir / ".storage" / "core.entity_registry"
    if not reg_file.exists():
        return None
    try:
        data = json.loads(reg_file.read_text(encoding="utf-8"))
        entities = data.get("data", {}).get("entities", [])
    except Exception as exc:
        log(f"WARNING: Could not parse {reg_file}: {exc}")
        return None

    candidates: dict[str, int] = {}
    patterns = (
        re.compile(r"^sensor\.([a-z0-9_]+)_state_of_charge$"),
        re.compile(r"^switch\.([a-z0-9_]+)_air_conditioning$"),
        re.compile(r"^switch\.([a-z0-9_]+)_charging$"),
    )
    for item in entities:
        eid = item.get("entity_id", "")
        platform = item.get("platform", "")
        for pat in patterns:
            m = pat.match(eid)
            if m:
                prefix = m.group(1)
                if prefix.startswith("mg_smart_") or prefix in ("mg_charging", "mg_preheat"):
                    continue
                weight = 10 if "saic" in platform.lower() else 1
                candidates[prefix] = candidates.get(prefix, 0) + weight

    if not candidates:
        return None
    best = max(candidates.items(), key=lambda kv: kv[1])[0]
    return best


def apply_locale(text: str, locale_path: Path) -> str:
    if not locale_path.exists():
        return text
    translations = json.loads(locale_path.read_text(encoding="utf-8"))
    for src, dst in translations.items():
        text = text.replace(src, str(dst))
    return text


def split_yaml_views(raw_yaml: str) -> list[str]:
    normalized = raw_yaml.replace("\r\n", "\n")
    body = re.sub(r"^views:\n", "", normalized)
    parts = re.split(r"(?m)(?=^  - type: sections\b)", body.rstrip())
    return [p for p in parts if p.strip()]


def build_cockpit_yaml() -> str:
    cockpit_view = split_yaml_views(
        (BUNDLE_DIR / "cockpit" / "mg_smart_cockpit_view.yaml").read_text(encoding="utf-8")
    )[0]
    charging_views = split_yaml_views(
        (BUNDLE_DIR / "charging" / "mg_smart_charging_dashboard.yaml").read_text(encoding="utf-8")
    )
    preheat_views = split_yaml_views(
        (BUNDLE_DIR / "preheat" / "mg_smart_preheat_dashboard.yaml").read_text(encoding="utf-8")
    )

    charging_main, analytics_view, driving_view = charging_views[0], charging_views[1], charging_views[2]
    preheat_view = preheat_views[0]

    if not re.search(r"(?m)^    path:", charging_main):
        charging_main = re.sub(
            r"(?m)^(    title: .+)$",
            r"\1\n    path: charging\n    icon: mdi:ev-station",
            charging_main,
            count=1,
        )
    if not re.search(r"(?m)^    path:", preheat_view):
        preheat_view = re.sub(
            r"(?m)^(    title: .+)$",
            r"\1\n    path: preheat",
            preheat_view,
            count=1,
        )
    preheat_view = re.sub(
        r"(?m)^    icon: mdi:car-electric$",
        "    icon: mdi:car-defrost-front",
        preheat_view,
        count=1,
    )

    ordered = [cockpit_view, charging_main, preheat_view, driving_view, analytics_view]
    return "views:\n" + "\n\n".join(ordered) + "\n"


def render_file(
    raw_text: str,
    prefix: str,
    wallbox_switch: str,
    language: str,
    locale_files: list[Path],
) -> str:
    text = raw_text.replace("\r\n", "\n")
    text = text.replace("YOUR_MG_PREFIX", prefix)
    if language != "en":
        for lf in locale_files:
            text = apply_locale(text, lf)
    wb = wallbox_switch.strip() if wallbox_switch and wallbox_switch.strip() else "none"
    text = text.replace("YOUR_WALLBOX_SWITCH", wb)
    return text


def validate_yaml(content: str, label: str) -> None:
    try:
        yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"Generated YAML invalid for {label}: {exc}") from exc


def write_if_changed(dest: Path, content: str) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.read_text(encoding="utf-8") == content:
        log(f"Unchanged: {dest}")
        return False
    dest.write_text(content, encoding="utf-8")
    log(f"Updated:   {dest}")
    return True


def ensure_configuration_yaml(
    config_dir: Path,
    dashboards_to_register: list[tuple[str, str, str, str]],
) -> bool:
    """Safely add packages and lovelace dashboard entries while preserving !include/!secret."""
    cfg_path = config_dir / "configuration.yaml"
    if not cfg_path.exists():
        log(f"WARNING: {cfg_path} not found; skipping configuration.yaml management.")
        return False

    orig = cfg_path.read_text(encoding="utf-8").replace("\r\n", "\n")
    updated = orig

    # 1. Ensure homeassistant: packages: !include_dir_named packages
    if not re.search(r"(?m)^\s*packages\s*:", updated):
        ha_match = re.search(r"(?m)^homeassistant:\s*$", updated)
        if ha_match:
            pos = ha_match.end()
            updated = updated[:pos] + "\n  packages: !include_dir_named packages" + updated[pos:]
        else:
            if not updated.endswith("\n"):
                updated += "\n"
            updated += "\nhomeassistant:\n  packages: !include_dir_named packages\n"

    # 2. Ensure lovelace: dashboards: entries
    missing_entries: list[str] = []
    for key, title, icon, filename in dashboards_to_register:
        if not re.search(rf"(?m)^    {re.escape(key)}:\s*$", updated):
            missing_entries.append(
                f"    {key}:\n"
                f"      mode: yaml\n"
                f"      title: {title}\n"
                f"      icon: {icon}\n"
                f"      show_in_sidebar: true\n"
                f"      filename: {filename}"
            )

    if missing_entries:
        block = "\n".join(missing_entries)
        dash_match = re.search(r"(?m)^  dashboards:\s*$", updated)
        lovelace_match = re.search(r"(?m)^lovelace:\s*$", updated)
        if dash_match:
            pos = dash_match.end()
            updated = updated[:pos] + "\n" + block + updated[pos:]
        elif lovelace_match:
            pos = lovelace_match.end()
            updated = updated[:pos] + "\n  dashboards:\n" + block + updated[pos:]
        else:
            if not updated.endswith("\n"):
                updated += "\n"
            updated += "\nlovelace:\n  dashboards:\n" + block + "\n"

    if updated == orig:
        log("Unchanged: configuration.yaml")
        return False

    backup_dir = config_dir / "mg_smart_suite_backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = backup_dir / f"configuration.yaml.{stamp}.bak"
    shutil.copy2(cfg_path, backup_path)
    cfg_path.write_text(updated, encoding="utf-8")
    log(f"Updated:   {cfg_path} (backup saved to {backup_path})")
    return True


def check_storage_dashboard_collisions(
    config_dir: Path,
    dashboards_to_register: list[tuple[str, str, str, str]],
) -> None:
    storage_file = config_dir / ".storage" / "lovelace_dashboards"
    if not storage_file.exists():
        return
    try:
        items = json.loads(storage_file.read_text(encoding="utf-8")).get("data", {}).get("items", [])
    except Exception:
        return
    existing_urls = {i.get("url_path") for i in items if i.get("mode") == "storage"}
    for key, title, _icon, _fn in dashboards_to_register:
        if key in existing_urls:
            log(
                f"WARNING: A UI-created dashboard with URL '{key}' ('{title}') already exists in Settings -> Dashboards. "
                f"Delete the UI copy to avoid conflicts with the YAML dashboard."
            )


def ha_api_call(path: str, payload: dict[str, Any] | None = None) -> tuple[int, str]:
    if not SUPERVISOR_TOKEN:
        return 0, "No SUPERVISOR_TOKEN"
    url = f"{SUPERVISOR_CORE_API}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={
            "Authorization": f"Bearer {SUPERVISOR_TOKEN}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")
    except Exception as exc:
        return -1, str(exc)


def reload_or_notify(cfg_changed: bool, files_changed: bool) -> None:
    if not SUPERVISOR_TOKEN or not (cfg_changed or files_changed):
        return

    code, body = ha_api_call("/config/core/check_config", {})
    log(f"Home Assistant config check returned HTTP {code}: {body[:200]}")

    if cfg_changed:
        ha_api_call(
            "/services/persistent_notification/create",
            {
                "notification_id": "mg_smart_suite_restart",
                "title": "MG Smart Suite: Restart Required",
                "message": (
                    "MG Smart Suite updated configuration.yaml (packages/dashboards). "
                    "Please restart Home Assistant once to activate the changes."
                ),
            },
        )
        return

    reload_services = [
        "input_boolean/reload",
        "input_number/reload",
        "input_text/reload",
        "input_select/reload",
        "input_datetime/reload",
        "template/reload",
        "script/reload",
        "automation/reload",
    ]
    for svc in reload_services:
        sc, _ = ha_api_call(f"/services/{svc}", {})
        log(f"Reloaded {svc} -> HTTP {sc}")


def deploy_once() -> None:
    opts = load_options()
    raw_prefix = str(opts.get("mg_prefix", "auto")).strip()
    language = str(opts.get("language", "en")).strip().lower() or "en"
    enable_charging = bool(opts.get("enable_charging", True))
    enable_preheat = bool(opts.get("enable_preheat", True))
    enable_cockpit = bool(opts.get("enable_cockpit", True))
    wallbox_switch = str(opts.get("wallbox_switch") or "").strip()
    manage_cfg = bool(opts.get("manage_configuration_yaml", True))
    auto_reload = bool(opts.get("auto_reload_ha", True))

    if raw_prefix in ("", "auto", "YOUR_MG_PREFIX"):
        prefix = detect_mg_prefix(HA_CONFIG_DIR)
        if not prefix:
            log(
                "ERROR: Could not auto-detect MG entity prefix from .storage/core.entity_registry. "
                "Ensure mg_saic is configured or set 'mg_prefix' manually in the add-on configuration."
            )
            return
        log(f"Auto-detected MG entity prefix: {prefix}")
    else:
        prefix = raw_prefix
        log(f"Using configured MG entity prefix: {prefix}")

    charging_locale = BUNDLE_DIR / "charging" / "locales" / f"{language}.json"
    preheat_locale = BUNDLE_DIR / "preheat" / "locales" / f"{language}.json"

    files_changed = False
    dashboards_to_register: list[tuple[str, str, str, str]] = []

    if enable_charging:
        pkg_raw = (BUNDLE_DIR / "charging" / "mg_smart_charging.yaml").read_text(encoding="utf-8")
        pkg_rendered = render_file(pkg_raw, prefix, wallbox_switch, language, [charging_locale])
        validate_yaml(pkg_rendered, "mg_smart_charging.yaml")
        files_changed |= write_if_changed(
            HA_CONFIG_DIR / "packages" / "mg_smart_charging.yaml", pkg_rendered
        )

        dash_raw = (BUNDLE_DIR / "charging" / "mg_smart_charging_dashboard.yaml").read_text(encoding="utf-8")
        dash_rendered = render_file(dash_raw, prefix, wallbox_switch, language, [charging_locale])
        validate_yaml(dash_rendered, "mg_smart_charging_dashboard.yaml")
        files_changed |= write_if_changed(
            HA_CONFIG_DIR / "dashboards" / "mg_smart_charging_dashboard.yaml", dash_rendered
        )
        dashboards_to_register.append(
            ("mg-charging", "MG Charging", "mdi:ev-station", "dashboards/mg_smart_charging_dashboard.yaml")
        )

    if enable_preheat:
        pkg_raw = (BUNDLE_DIR / "preheat" / "mg_smart_preheat.yaml").read_text(encoding="utf-8")
        pkg_rendered = render_file(pkg_raw, prefix, wallbox_switch, language, [preheat_locale])
        validate_yaml(pkg_rendered, "mg_smart_preheat.yaml")
        files_changed |= write_if_changed(
            HA_CONFIG_DIR / "packages" / "mg_smart_preheat.yaml", pkg_rendered
        )

        dash_raw = (BUNDLE_DIR / "preheat" / "mg_smart_preheat_dashboard.yaml").read_text(encoding="utf-8")
        dash_rendered = render_file(dash_raw, prefix, wallbox_switch, language, [preheat_locale])
        validate_yaml(dash_rendered, "mg_smart_preheat_dashboard.yaml")
        files_changed |= write_if_changed(
            HA_CONFIG_DIR / "dashboards" / "mg_smart_preheat_dashboard.yaml", dash_rendered
        )
        dashboards_to_register.append(
            ("mg-preheat", "MG Preheat", "mdi:car-defrost-front", "dashboards/mg_smart_preheat_dashboard.yaml")
        )

    if enable_cockpit:
        cockpit_raw = build_cockpit_yaml()
        cockpit_rendered = render_file(
            cockpit_raw, prefix, wallbox_switch, language, [charging_locale, preheat_locale]
        )
        validate_yaml(cockpit_rendered, "mg_smart_cockpit_dashboard.yaml")
        files_changed |= write_if_changed(
            HA_CONFIG_DIR / "dashboards" / "mg_smart_cockpit_dashboard.yaml", cockpit_rendered
        )
        dashboards_to_register.append(
            ("mg-cockpit", "MG Cockpit", "mdi:car-electric", "dashboards/mg_smart_cockpit_dashboard.yaml")
        )

    cfg_changed = False
    if manage_cfg and dashboards_to_register:
        cfg_changed = ensure_configuration_yaml(HA_CONFIG_DIR, dashboards_to_register)
        check_storage_dashboard_collisions(HA_CONFIG_DIR, dashboards_to_register)

    if auto_reload:
        reload_or_notify(cfg_changed, files_changed)

    log("MG Smart Suite sync complete.")


def main() -> int:
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    try:
        deploy_once()
    except Exception as exc:
        log(f"FATAL: {exc}")
        return 1

    if os.environ.get("RUN_ONCE") == "1":
        return 0

    # Stay alive cleanly so Home Assistant Supervisor automatically restarts this add-on on updates
    log("Waiting for add-on updates or configuration changes...")
    while not _STOP_REQUESTED:
        time.sleep(5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
