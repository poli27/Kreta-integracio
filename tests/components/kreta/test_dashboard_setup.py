"""Packaged native dashboard registration tests; no real student data."""
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components import frontend, lovelace
from custom_components.kreta.const import DOMAIN
from custom_components.kreta.dashboard_setup import (
    STATIC_URL, URL_PATH, FRONTEND, async_ensure_dashboard,
    async_remove_dashboard_if_unused,
)


@pytest.fixture
def prepared(hass):
    hass.data[DOMAIN] = {"fixture-one": object()}
    hass.data[frontend.DATA_EXTRA_MODULE_URL] = set()
    data = lovelace.LovelaceData("storage", {}, None, {})
    hass.data[lovelace.LOVELACE_DATA] = data
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    return data


async def test_real_native_yaml_and_shared_lifecycle(hass, prepared):
    await async_ensure_dashboard(hass)
    dashboard = prepared.dashboards[URL_PATH]
    assert len((await dashboard.async_load(False))["views"]) == 6
    assert dashboard.mode == "yaml"
    assert hass.data[frontend.DATA_PANELS][URL_PATH].require_admin
    assert hass.data[frontend.DATA_EXTRA_MODULE_URL] == {STATIC_URL}
    route = hass.http.async_register_static_paths.await_args.args[0][0]
    assert route.url_path == STATIC_URL and route.path == str(FRONTEND / "kreta-dashboard.js")
    assert not route.cache_headers
    hass.data[DOMAIN]["fixture-two"] = object()
    await async_ensure_dashboard(hass)
    hass.http.async_register_static_paths.assert_awaited_once()
    hass.data[DOMAIN].pop("fixture-one")
    await async_remove_dashboard_if_unused(hass)
    assert prepared.dashboards[URL_PATH] is dashboard
    hass.data[DOMAIN].clear()
    await async_remove_dashboard_if_unused(hass)
    assert URL_PATH not in prepared.dashboards
    assert URL_PATH not in prepared.yaml_dashboards
    assert URL_PATH not in hass.data[frontend.DATA_PANELS]
    hass.data[DOMAIN]["fixture-three"] = object()
    await async_ensure_dashboard(hass)
    assert URL_PATH in prepared.dashboards
    hass.http.async_register_static_paths.assert_awaited_once()


@pytest.mark.parametrize("kind", ["dashboard", "yaml", "panel"])
async def test_preexisting_dashboard_not_overwritten(hass, prepared, kind):
    existing = object()
    if kind == "dashboard":
        mapping = prepared.dashboards
    elif kind == "yaml":
        mapping = prepared.yaml_dashboards
    else:
        mapping = hass.data.setdefault(frontend.DATA_PANELS, {})
    mapping[URL_PATH] = existing
    await async_ensure_dashboard(hass)
    assert not hass.data[frontend.DATA_EXTRA_MODULE_URL]
    assert mapping[URL_PATH] is existing
    hass.data[DOMAIN].clear()
    await async_remove_dashboard_if_unused(hass)
    assert mapping[URL_PATH] is existing


async def test_unsupported_core_and_headless(hass, prepared):
    hass.data.pop(lovelace.LOVELACE_DATA)
    await async_ensure_dashboard(hass)
    assert not prepared.dashboards
    hass.data.pop(frontend.DATA_EXTRA_MODULE_URL)
    await async_ensure_dashboard(hass)
    await async_remove_dashboard_if_unused(hass)


async def test_registration_failure_does_not_leave_dashboard(hass, prepared):
    with patch.object(frontend, "async_register_built_in_panel", side_effect=ValueError("test")):
        await async_ensure_dashboard(hass)
    assert URL_PATH not in prepared.dashboards
    assert URL_PATH not in prepared.yaml_dashboards
    await async_ensure_dashboard(hass)
    assert URL_PATH in prepared.dashboards


async def test_own_panel_replaced_preserve_external(hass, prepared):
    await async_ensure_dashboard(hass)
    external = object()
    prepared.dashboards[URL_PATH] = external
    prepared.yaml_dashboards[URL_PATH] = external
    hass.data[frontend.DATA_PANELS][URL_PATH] = external
    hass.data[DOMAIN].clear()
    await async_remove_dashboard_if_unused(hass)
    assert prepared.dashboards[URL_PATH] is external
    assert prepared.yaml_dashboards[URL_PATH] is external
    assert hass.data[frontend.DATA_PANELS][URL_PATH] is external


async def test_static_registration_failure_is_optional(hass, prepared):
    hass.http.async_register_static_paths.side_effect = RuntimeError("test")
    await async_ensure_dashboard(hass)
    assert URL_PATH not in prepared.dashboards
    assert not hass.data[frontend.DATA_EXTRA_MODULE_URL]

async def test_explicit_packaged_yaml_loads_module_preserves_panel(hass, prepared):
    existing = {"filename": str(FRONTEND / "dashboard.yaml")}
    prepared.yaml_dashboards[URL_PATH] = existing
    await async_ensure_dashboard(hass)
    assert prepared.yaml_dashboards[URL_PATH] is existing
    assert hass.data[frontend.DATA_EXTRA_MODULE_URL] == {STATIC_URL}
    assert URL_PATH not in prepared.dashboards
