"""Shared entity base for Kreta platforms."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import KretaRuntimeData
from .const import DOMAIN


class KretaEntity(CoordinatorEntity):
    """Base entity providing the shared Kreta device_info block."""

    _attr_has_entity_name = True
    _legacy_object_id: str | None = None

    @property
    def suggested_object_id(self) -> str | None:
        """Keep pre-translation object IDs on fresh installs as well."""
        return self._legacy_object_id or super().suggested_object_id

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the entity and store the owning config entry."""
        super().__init__(runtime_data.coordinator)
        self._entry = entry

    @property
    def device_info(self) -> DeviceInfo:
        """Return shared device info."""
        profile = self.coordinator.data.profile if self.coordinator.data else None
        # Device metadata has no manufacturer/model translation fields in HA.
        # Match the configured HA locale without creating or renaming user areas.
        hass = getattr(self, "hass", None) or getattr(self.coordinator, "hass", None)
        hu = getattr(getattr(hass, "config", None), "language", "en") == "hu"
        return DeviceInfo(
            identifiers={(DOMAIN, self._entry.entry_id)},
            manufacturer="Nem hivatalos KRÉTA-integráció" if hu else "Unofficial KRÉTA integration",
            model="Tanulói fiók" if hu else "Pupil account",
            name=profile.student_name if profile and profile.student_name else self._entry.title,
            configuration_url="https://github.com/poli27/Kreta-integracio",
        )
