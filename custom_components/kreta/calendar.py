"""Calendar platform for Kreta."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import KretaRuntimeData
from .api.models import MergedCalendarEvent
from .const import DOMAIN
from .entity import KretaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Kreta calendar entities from a config entry."""
    runtime_data: KretaRuntimeData = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        KretaCalendarEntity(entry, runtime_data),
        KretaDailyCalendarEntity(entry, runtime_data),
    ])


class KretaCalendarEntity(KretaEntity, CalendarEntity):
    """Representation of Kreta events as a calendar."""

    _unrecorded_attributes = frozenset({"student"})
    # Hide new detailed calendars in native monthly UI, not disable them.
    # Existing registry entries and explicit calendar service calls are unchanged.
    _attr_entity_registry_visible_default = False

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        """Initialize the calendar entity."""
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_calendar"
        self._attr_name = "Timetable"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info for the pupil/account, with a configuration URL."""
        info = super().device_info
        info["configuration_url"] = "https://github.com/major/kreta-homeassistant"
        return info

    @property
    def event(self) -> CalendarEvent | None:
        """Return the current or next upcoming event."""
        if self.coordinator.data is None:
            return None

        now = dt_util.now()
        active_event: MergedCalendarEvent | None = None
        next_event: MergedCalendarEvent | None = None

        for event in self.coordinator.data.events:
            if event.start <= now <= event.end:
                active_event = event
                break
            if event.start >= now:
                next_event = event
                break

        selected = active_event or next_event
        if selected is None:
            return None
        return selected.as_calendar_event()

    async def async_get_events(
        self,
        hass: HomeAssistant,
        start_date: datetime,
        end_date: datetime,
    ) -> list[CalendarEvent]:
        """Return calendar events in the configured range."""
        del hass
        if self.coordinator.data is None:
            return []
        return [
            event.as_calendar_event()
            for event in self.coordinator.data.events
            if event.end > start_date and event.start < end_date
        ]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra state attributes."""
        if self.coordinator.data is None:
            return {}
        return {
            "student": self.coordinator.data.profile.as_dict(),
            "lessons_count": self.coordinator.data.lessons_count,
            "tests_count": self.coordinator.data.tests_count,
            "range_start": self.coordinator.data.range_start.isoformat(),
            "range_end": self.coordinator.data.range_end.isoformat(),
        }


class KretaDailyCalendarEntity(KretaEntity, CalendarEntity):
    """Optional calendar view with a single all-day entry per teaching day.

    This is derived from the same existing read-only coordinator. The detailed
    calendar and its entity ID, role mapping and event list are unchanged.
    """

    _attr_icon = "mdi:calendar-multiselect"
    _unrecorded_attributes = frozenset({"description", "message"})

    def __init__(self, entry: ConfigEntry, runtime_data: KretaRuntimeData) -> None:
        super().__init__(entry, runtime_data)
        self._attr_unique_id = f"{entry.entry_id}_calendar_daily_summary"
        self._attr_name = "Napi órarend"

    @property
    def _summary_title(self) -> str:
        # A local user may rename the entity (e.g. to a preferred short name).
        custom_name = getattr(getattr(self, "registry_entry", None), "name", None)
        if isinstance(custom_name, str) and custom_name.strip():
            return custom_name.strip()
        data = self.coordinator.data
        student = data.profile.student_name if data else None
        return f"{student} órarendje" if student else "Napi órarend"

    def _events(self) -> list[CalendarEvent]:
        data = self.coordinator.data
        if data is None:
            return []
        grouped: dict[date, list[MergedCalendarEvent]] = defaultdict(list)
        for event in data.events:
            if event.source in {"lesson", "lesson_with_exam", "exam_only"}:
                grouped[dt_util.as_local(event.start).date()].append(event)
        return [
            CalendarEvent(
                start=day,
                end=day + timedelta(days=1),
                summary=self._summary_title,
                description="\n\n".join(
                    _daily_event_line(event)
                    for event in sorted(events, key=lambda event: (
                        event.source == "exam_only", event.start, event.end,
                        event.lesson_index or 0, event.summary,
                    ))
                ),
            )
            for day, events in sorted(grouped.items())
        ]

    @property
    def event(self) -> CalendarEvent | None:
        now = dt_util.now()
        return next((event for event in self._events() if event.end_datetime_local > now), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        del hass
        return [
            event for event in self._events()
            if event.end_datetime_local > start_date and event.start_datetime_local < end_date
        ]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"calendar_type": "daily_timetable_summary"}


def _daily_event_line(event: MergedCalendarEvent) -> str:
    subject = event.subject_name or event.summary
    if event.source == "exam_only":
        parts = [f"⚠️ Számonkérés – {subject} (pontos időpont nélkül)"]
        teacher = event.exam.teacher_name if event.exam else event.teacher_name
        if teacher:
            parts.append(f"Tanár: {teacher}")
    else:
        start = dt_util.as_local(event.start).strftime("%H:%M")
        end = dt_util.as_local(event.end).strftime("%H:%M")
        parts = [f"{start}–{end} – {subject}"]
        if event.teacher_name:
            parts.append(f"Tanár: {event.teacher_name}")
        if event.substitute_teacher_name:
            parts.append(f"Helyettesítő tanár: {event.substitute_teacher_name}")
        if event.exam:
            parts.append("⚠️ Számonkérés")
    if event.exam and event.exam.theme:
        parts.append(f"Téma: {event.exam.theme}")
    return " · ".join(parts)
