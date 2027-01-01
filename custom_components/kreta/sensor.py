"""Sensor platform for Kreta."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from . import KretaRuntimeData
from .const import (
    ATTR_COMPACT_EVENTS_JSON,
    ATTR_EVENTS,
    ATTR_EVENTS_JSON,
    ATTR_GRADES_JSON,
    ATTR_HOMEWORK_JSON,
    ATTR_LAST_ERROR,
    ATTR_LAST_ERROR_TIME,
    ATTR_LAST_SUCCESS,
    ATTR_RANGE_END,
    ATTR_RANGE_START,
    ATTR_SCHOOL_YEAR_JSON,
    DOMAIN,
)
from .entity import KretaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Kreta sensor entities."""
    runtime_data: KretaRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        KretaJsonSensor(entry, runtime_data),
        KretaCompactJsonSensor(entry, runtime_data),
        KretaLastRefreshSensor(entry, runtime_data),
        KretaUpdateStatusSensor(entry, runtime_data),
        KretaGradesJsonSensor(entry, runtime_data),
        KretaNewGradesSensor(entry, runtime_data),
        KretaHomeworkJsonSensor(entry, runtime_data),
        KretaUpcomingHomeworkSensor(entry, runtime_data),
        KretaSchoolYearJsonSensor(entry, runtime_data),
        KretaNextSchoolEventSensor(entry, runtime_data),
        KretaInboxSensor(entry, runtime_data),
        KretaOngoingCasesSensor(entry, runtime_data),
        KretaOfficeHoursSensor(entry, runtime_data),
        KretaProfileSensor(entry, runtime_data),
    ])


class KretaJsonSensor(KretaEntity, SensorEntity):
    """A sensor exposing Kreta data for machine processing.

    Enabled by default for the optional portable dashboard.
    Large attributes (events list, full JSON payload) are excluded from the
    recorder via _unrecorded_attributes so they are available at runtime for
    automations and templates without hitting the 16 KB storage limit.

    Student profile fields live on the separate KretaProfileSensor instead,
    since that data doesn't belong with the (disabled-by-default) timetable
    payload.
    """

    _attr_icon = "mdi:code-json"
    _attr_entity_registry_enabled_default = True
    _unrecorded_attributes = frozenset({ATTR_EVENTS_JSON, ATTR_EVENTS})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_json"
        self._attr_translation_key = "json"
        self._legacy_object_id = "Timetable JSON"

    @property
    def native_value(self) -> str | None:
        """Return a stable short state value.

        Home Assistant state values are length-limited, so the full JSON payload
        is exposed in attributes while the state tracks the last refresh time.
        """
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.last_success.isoformat()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the structured timetable payload."""
        if self.coordinator.data is None:
            return {}
        return {
            ATTR_EVENTS: [event.as_dict() for event in self.coordinator.data.events],
            ATTR_EVENTS_JSON: self.coordinator.data.payload_json,
            ATTR_RANGE_START: self.coordinator.data.range_start.isoformat(),
            ATTR_RANGE_END: self.coordinator.data.range_end.isoformat(),
            ATTR_LAST_SUCCESS: self.coordinator.data.last_success.isoformat(),
            "lessons_count": self.coordinator.data.lessons_count,
            "tests_count": self.coordinator.data.tests_count,
        }


class KretaCompactJsonSensor(KretaEntity, SensorEntity):
    """A sensor exposing a compact daily Kreta timetable for space-constrained consumers.

    Enabled by default because the payload (~4 KB) is small enough to avoid HA
    recorder issues.  The format groups lessons by date and strips verbose fields
    to keep the payload lean (e.g. for ESP32-based displays).
    """

    _attr_icon = "mdi:code-json"
    _unrecorded_attributes = frozenset({ATTR_COMPACT_EVENTS_JSON})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_compact_json"
        self._attr_translation_key = "compact_json"
        self._legacy_object_id = "Compact Timetable JSON"

    @property
    def native_value(self) -> int | None:
        """Return the number of school days covered by the compact payload."""
        if self.coordinator.data is None:
            return None
        return len({event.start.date() for event in self.coordinator.data.events})

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the compact timetable payload."""
        if self.coordinator.data is None:
            return {}
        return {
            ATTR_COMPACT_EVENTS_JSON: self.coordinator.data.compact_payload_json,
        }


class KretaLastRefreshSensor(KretaEntity, SensorEntity):
    """A sensor reporting the last successful refresh timestamp."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:clock-check"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_last_refresh"
        self._attr_translation_key = "last_refresh"
        self._legacy_object_id = "Last Refresh"

    @property
    def native_value(self) -> datetime | None:
        """Return the last successful refresh as a datetime."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.last_success


class KretaUpdateStatusSensor(KretaEntity, SensorEntity):
    """A sensor reporting the status of the last data update."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["ok", "error"]
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:sync-alert"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_update_status"
        self._attr_translation_key = "update_status"
        self._legacy_object_id = "Update Status"

    @property
    def native_value(self) -> str:
        """Return 'ok' or 'error' based on last update outcome."""
        return "ok" if self.coordinator.last_update_success else "error"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details about the last update attempt."""
        attrs: dict[str, Any] = {}
        if self.coordinator.data is not None:
            attrs[ATTR_LAST_SUCCESS] = self.coordinator.data.last_success.isoformat()
            attrs[ATTR_RANGE_START] = self.coordinator.data.range_start.isoformat()
            attrs[ATTR_RANGE_END] = self.coordinator.data.range_end.isoformat()
            attrs["lessons_count"] = self.coordinator.data.lessons_count
            attrs["tests_count"] = self.coordinator.data.tests_count
        if self.coordinator.last_error_message is not None:
            attrs[ATTR_LAST_ERROR] = self.coordinator.last_error_message
        if self.coordinator.last_error_time is not None:
            attrs[ATTR_LAST_ERROR_TIME] = self.coordinator.last_error_time.isoformat()
        return attrs


class KretaGradesJsonSensor(KretaEntity, SensorEntity):
    """A sensor exposing recorded grades for machine processing.

    Enabled by default for the optional portable dashboard.
    """

    _attr_icon = "mdi:school"
    _attr_entity_registry_enabled_default = True
    _unrecorded_attributes = frozenset({ATTR_GRADES_JSON})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_grades_json"
        self._attr_translation_key = "grades_json"
        self._legacy_object_id = "Grades JSON"

    @property
    def native_value(self) -> int | None:
        """Return the number of grades in the fetched window."""
        if self.coordinator.data is None:
            return None
        return len(self.coordinator.data.grades)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the structured grades payload."""
        if self.coordinator.data is None:
            return {}
        return {ATTR_GRADES_JSON: self.coordinator.data.grades_json}


class KretaNewGradesSensor(KretaEntity, SensorEntity):
    """A sensor reporting the number of grades in the fetched window."""

    _attr_icon = "mdi:school"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_new_grades"
        self._attr_translation_key = "new_grades"
        self._legacy_object_id = "New Grades"

    @property
    def native_value(self) -> int | None:
        """Return the number of grades in the fetched window."""
        if self.coordinator.data is None:
            return None
        return len(self.coordinator.data.grades)


class KretaHomeworkJsonSensor(KretaEntity, SensorEntity):
    """A sensor exposing homework for machine processing.

    Enabled by default for the optional portable dashboard.
    """

    _attr_icon = "mdi:notebook-edit"
    _attr_entity_registry_enabled_default = True
    _unrecorded_attributes = frozenset({ATTR_HOMEWORK_JSON})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_homework_json"
        self._attr_translation_key = "homework_json"
        self._legacy_object_id = "Homework JSON"

    @property
    def native_value(self) -> int | None:
        """Return the number of homework items in the fetched window."""
        if self.coordinator.data is None or self.coordinator.data.homework is None:
            return None
        return len(self.coordinator.data.homework)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the structured homework payload."""
        if self.coordinator.data is None:
            return {}
        data = self.coordinator.data
        attrs: dict[str, Any] = {
            ATTR_HOMEWORK_JSON: data.homework_json,
            "status": "ok" if data.homework is not None else "error",
        }
        if data.homework is None:
            attrs["error"] = getattr(data, "homework_error", None) or "A házi feladatok nem érhetők el."
        return attrs


class KretaUpcomingHomeworkSensor(KretaEntity, SensorEntity):
    """A sensor reporting the number of homework items in the fetched window."""

    _attr_icon = "mdi:notebook-edit"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_upcoming_homework"
        self._attr_translation_key = "upcoming_homework"
        self._legacy_object_id = "Upcoming Homework"

    @property
    def native_value(self) -> int | None:
        """Return the number of homework items in the fetched window."""
        if self.coordinator.data is None or self.coordinator.data.homework is None:
            return None
        return len(self.coordinator.data.homework)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if data is None:
            return {"status": "unavailable"}
        if data.homework is None:
            return {"status": "error", "error": getattr(data, "homework_error", None)
                    or "A házi feladatok nem érhetők el."}
        return {"status": "ok"}


class KretaSchoolYearJsonSensor(KretaEntity, SensorEntity):
    """A sensor exposing the whole school-year calendar for machine processing.

    Enabled by default for the optional portable dashboard.
    """

    _attr_icon = "mdi:calendar-star"
    _attr_entity_registry_enabled_default = True
    _unrecorded_attributes = frozenset({ATTR_SCHOOL_YEAR_JSON})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_school_year_json"
        self._attr_translation_key = "school_year_json"
        self._legacy_object_id = "School Year Calendar JSON"

    @property
    def native_value(self) -> int | None:
        """Return the number of school-year calendar entries."""
        if self.coordinator.data is None:
            return None
        return len(self.coordinator.data.school_year_calendar)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the structured school-year calendar payload."""
        if self.coordinator.data is None:
            return {}
        return {ATTR_SCHOOL_YEAR_JSON: self.coordinator.data.school_year_json}


class KretaNextSchoolEventSensor(KretaEntity, SensorEntity):
    """A sensor reporting the next upcoming school-year calendar entry."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-star"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_next_school_event"
        self._attr_translation_key = "next_school_event"
        self._legacy_object_id = "Next School Year Event"

    def _next_milestone(self):
        """Return the earliest school-year calendar entry on or after today."""
        if self.coordinator.data is None:
            return None
        today = dt_util.now().date()
        upcoming = [
            milestone
            for milestone in self.coordinator.data.school_year_calendar
            if milestone.event_date >= today
        ]
        return upcoming[0] if upcoming else None

    @property
    def native_value(self) -> date | None:
        """Return the date of the next school-year calendar entry."""
        milestone = self._next_milestone()
        return milestone.event_date if milestone else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the type code and description of the next school-year calendar entry."""
        milestone = self._next_milestone()
        if milestone is None:
            return {}
        return {"day_type": milestone.day_type, "description": milestone.description}


class KretaProfileSensor(KretaEntity, SensorEntity):
    """A sensor reporting the student's name, with the rest of the profile as attributes.

    Enabled by default — unlike the Timetable JSON sensor, this payload is
    small. Sensitive identity fields (mother's name, birth date/place, phone,
    email) are excluded from the recorder via _unrecorded_attributes so they
    stay usable at runtime without being permanently logged to history.
    """

    _attr_icon = "mdi:account-child"
    _unrecorded_attributes = frozenset(
        {"mother_name", "birth_date", "birth_place", "phone_number", "email", "education_id", "birth_name", "dashboard_entities"}
    )

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the sensor."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_profile"
        self._attr_translation_key = "profile"
        self._legacy_object_id = "Profile"
        self._dashboard_entry_id = entry.entry_id

    @property
    def native_value(self) -> str | None:
        """Return the student's name."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.profile.student_name

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the rest of the profile fields."""
        if self.coordinator.data is None:
            return {}
        attrs = self.coordinator.data.profile.as_dict()
        attrs.pop("student_name", None)
        if getattr(self, "hass", None) is None:
            return attrs
        registry = er.async_get(self.hass)
        roles = {"json": "sensor", "compact_json": "sensor", "last_refresh": "sensor", "update_status": "sensor",
                 "grades_json": "sensor", "new_grades": "sensor", "homework_json": "sensor", "upcoming_homework": "sensor",
                 "school_year_json": "sensor", "next_school_event": "sensor", "profile": "sensor",
                 "inbox": "sensor", "ongoing_cases": "sensor", "office_hours": "sensor",
                 "calendar": "calendar", "refresh": "button", "school_day": "binary_sensor",
                 "school_day_tomorrow": "binary_sensor", "exam_day": "binary_sensor", "exam_day_tomorrow": "binary_sensor"}
        attrs["dashboard_entities"] = {role: entity_id for role, entity_domain in roles.items()
            if (entity_id := registry.async_get_entity_id(entity_domain, DOMAIN, f"{self._dashboard_entry_id}_{role}"))}
        attrs["dashboard_entities"]["profile"] = self.entity_id
        return attrs


class _KretaEAdminSensor(KretaEntity, SensorEntity):
    """Runtime-only, read-only view of a whitelisted e-Administration list."""

    _unrecorded_attributes = frozenset({"entries"})
    _data_name: str
    _error_name: str

    @property
    def native_value(self) -> int | str | None:
        """A successful empty inbox/case list is 0; a failed fetch is error."""
        if self.coordinator.data is None:
            return None
        entries = getattr(self.coordinator.data, self._data_name)
        return len(entries) if entries is not None else "error"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Do not expose original response data or sensitive case details."""
        if self.coordinator.data is None:
            return {"status": "unavailable"}
        data = self.coordinator.data
        entries = getattr(data, self._data_name)
        if entries is None:
            return {
                "status": "error",
                "error": getattr(data, self._error_name) or "A KRÉTA-adatok nem érhetők el.",
            }
        return {
            "status": "ok",
            "entries": entries,
            "last_success": data.last_success.isoformat(),
        }


class KretaInboxSensor(_KretaEAdminSensor):
    """Count and safe metadata of incoming messages; no read-marking."""

    _attr_icon = "mdi:email-outline"
    _data_name = "inbox"
    _error_name = "inbox_error"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_inbox"
        self._attr_translation_key = "inbox"
        self._legacy_object_id = "Inbox"


class KretaOngoingCasesSensor(_KretaEAdminSensor):
    """Count and safe metadata of ongoing cases; no write operations."""

    _attr_icon = "mdi:clipboard-list-outline"
    _data_name = "ongoing_cases"
    _error_name = "cases_error"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_ongoing_cases"
        self._attr_translation_key = "ongoing_cases"
        self._legacy_object_id = "Ongoing Cases"


class KretaOfficeHoursSensor(_KretaEAdminSensor):
    """Read-only office hours delivered by KRÉTA."""

    _attr_icon = "mdi:account-clock-outline"
    _data_name = "office_hours"
    _error_name = "office_error"

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_office_hours"
        self._attr_translation_key = "office_hours"
        self._legacy_object_id = "Office Hours"
