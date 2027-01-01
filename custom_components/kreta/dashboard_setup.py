"""Install the packaged frontend without modifying Home Assistant storage."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_RUNTIME = "kreta_dashboard_runtime"
URL_PATH = "dashboard-kreta"
STATIC_URL = "/kreta_static/kreta-dashboard.js"
FRONTEND = Path(__file__).parent / "frontend"


@dataclass
class _Runtime:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    static_registered: bool = False
    module_registered: bool = False
    dashboard: Any = None
    config: dict | None = None
    panel: Any = None


async def async_ensure_dashboard(hass: HomeAssistant) -> None:
    """Load optional shared frontend and add only an unused dashboard path."""
    try:
        from homeassistant.components import frontend, lovelace
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.components.lovelace.dashboard import LovelaceYAML
    except ImportError as err:
        _LOGGER.warning("Automatic KRÉTA dashboard unavailable (%s)", type(err).__name__)
        return

    runtime = hass.data.setdefault(_RUNTIME, _Runtime())
    async with runtime.lock:
        if not hass.data.get(DOMAIN):
            return
        try:
            if not getattr(hass, "http", None) or frontend.DATA_EXTRA_MODULE_URL not in hass.data:
                return
            if not runtime.static_registered:
                await hass.http.async_register_static_paths([
                    StaticPathConfig(STATIC_URL, str(FRONTEND / "kreta-dashboard.js"), False)
                ])
                runtime.static_registered = True
            data = hass.data.get(lovelace.LOVELACE_DATA)
            dashboards = getattr(data, "dashboards", None)
            yaml_dashboards = getattr(data, "yaml_dashboards", None)
            if not isinstance(dashboards, dict) or not isinstance(yaml_dashboards, dict):
                return

            def occupied() -> bool:
                return (
                    URL_PATH in dashboards or URL_PATH in yaml_dashboards
                    or URL_PATH in hass.data.get(frontend.DATA_PANELS, {})
                )

            # A pre-existing custom dashboard may use a different custom-card
            # version. Keep its module loading order intact. Explicit packaged
            # YAML fallback is compatible with this module.
            existing_yaml = yaml_dashboards.get(URL_PATH)
            packaged_yaml = (
                isinstance(existing_yaml, dict)
                and isinstance(existing_yaml.get("filename"), str)
                and hass.config.path(existing_yaml["filename"]) == str(FRONTEND / "dashboard.yaml")
            )
            if occupied() and runtime.dashboard is None and not packaged_yaml:
                _LOGGER.info("Existing KRÉTA dashboard path preserved")
                return
            if not runtime.module_registered:
                frontend.add_extra_js_url(hass, STATIC_URL)
                runtime.module_registered = True
            if occupied():
                return

            config = {
                "filename": str(FRONTEND / "dashboard.yaml"), "mode": "yaml",
                "title": "KRÉTA", "icon": "mdi:school", "show_in_sidebar": True,
                "require_admin": True,
            }
            dashboard = LovelaceYAML(hass, URL_PATH, config)
            # Validate the packaged YAML before registering a user-visible panel.
            await dashboard.async_load(False)
            if occupied() or not hass.data.get(DOMAIN):
                return
            dashboards[URL_PATH] = dashboard
            yaml_dashboards[URL_PATH] = config
            try:
                frontend.async_register_built_in_panel(
                    hass, "lovelace", sidebar_title="KRÉTA", sidebar_icon="mdi:school",
                    frontend_url_path=URL_PATH, config={"mode": "yaml"},
                    require_admin=True, update=False,
                )
            except Exception:
                if dashboards.get(URL_PATH) is dashboard:
                    dashboards.pop(URL_PATH)
                if yaml_dashboards.get(URL_PATH) is config:
                    yaml_dashboards.pop(URL_PATH)
                raise
            runtime.dashboard = dashboard
            runtime.config = config
            runtime.panel = hass.data.get(frontend.DATA_PANELS, {}).get(URL_PATH)
        except Exception as err:
            # Frontend incompatibility must never prevent calendar or sensors from loading.
            _LOGGER.warning("Automatic KRÉTA dashboard unavailable (%s)", type(err).__name__)


async def async_remove_dashboard_if_unused(hass: HomeAssistant) -> None:
    """Remove only our own in-memory panel after the final entry unloads."""
    try:
        from homeassistant.components import frontend, lovelace
    except ImportError:
        return

    runtime = hass.data.get(_RUNTIME)
    if runtime is None:
        return
    async with runtime.lock:
        if hass.data.get(DOMAIN) or runtime.dashboard is None:
            return
        data = hass.data.get(lovelace.LOVELACE_DATA)
        dashboards = getattr(data, "dashboards", {})
        yaml_dashboards = getattr(data, "yaml_dashboards", {})
        panels = hass.data.get(frontend.DATA_PANELS, {})
        if dashboards.get(URL_PATH) is runtime.dashboard:
            dashboards.pop(URL_PATH)
        if yaml_dashboards.get(URL_PATH) is runtime.config:
            yaml_dashboards.pop(URL_PATH)
        if runtime.panel is not None and panels.get(URL_PATH) is runtime.panel:
            frontend.async_remove_panel(hass, URL_PATH)
        runtime.dashboard = runtime.config = runtime.panel = None
        # The HTTP route and module stay registered until HA exits, avoiding
        # duplicate router registration and preserving other dashboards using the asset.
