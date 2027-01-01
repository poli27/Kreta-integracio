"""Calendar daily-summary contract; synthetic profiles only."""
from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant.util import dt as dt_util
from homeassistant.helpers import entity_registry as er
from homeassistant.const import Platform
from custom_components.kreta.api.models import StudentProfile
from custom_components.kreta.coordinator import KretaCoordinatorData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kreta import KretaRuntimeData
from custom_components.kreta.api.models import MergedCalendarEvent, AnnouncedTest
from custom_components.kreta.calendar import (
    KretaDailyCalendarEntity, KretaCalendarEntity, async_setup_entry,
)
from custom_components.kreta.const import DOMAIN

TZ = ZoneInfo("Europe/Budapest")


def fixture_event(day, hour, name="Matematika", source="lesson", exam=None, teacher=None):
    start = datetime(2027, 1, day, hour, tzinfo=TZ)
    return MergedCalendarEvent(
        uid=f"fixture-{day}-{hour}-{name}", start=start, end=start + timedelta(minutes=45),
        summary=name, description=None, location=None, lesson_index=None,
        subject_name=name, exam=exam, source=source,
        teacher_name=teacher, substitute_teacher_name="Helyettes fixture" if teacher else None,
    )


def runtime(events, name="Tanuló fixture"):
    return KretaRuntimeData(
        client=None,
        coordinator=SimpleNamespace(data=SimpleNamespace(
            profile=SimpleNamespace(student_name=name), events=events,
        )),
    )


async def test_daily_calendar_preserves_detail_and_registers_both(hass):
    with patch.object(dt_util, "DEFAULT_TIME_ZONE", TZ):
        exam = AnnouncedTest(date(2027, 1, 4), None, "Irodalom", "Vizsgáztató fixture", None, "Téma fixture", None)
        original = [
            fixture_event(4, 10, "Matematika", teacher="Tanár fixture"),
            fixture_event(5, 8, "Ének-zene"),
            fixture_event(4, 0, "Irodalom", source="exam_only", exam=exam),
            fixture_event(4, 8, "Környezetismeret", source="lesson_with_exam", exam=exam),
        ]
        entry = MockConfigEntry(domain=DOMAIN, title="Fixture", data={})
        source = runtime(original)
        hass.data[DOMAIN] = {entry.entry_id: source}
        added = []
        await async_setup_entry(hass, entry, added.extend)
        detail, daily = added
        assert isinstance(detail, KretaCalendarEntity)
        assert isinstance(daily, KretaDailyCalendarEntity)
        assert detail.unique_id == f"{entry.entry_id}_calendar"
        assert detail.entity_registry_visible_default is False
        assert detail.entity_registry_enabled_default is True
        assert daily.entity_registry_visible_default is True
        assert daily.unique_id == f"{entry.entry_id}_calendar_daily_summary"
        assert daily.extra_state_attributes["calendar_type"] == "daily_timetable_summary"
        start = datetime(2027, 1, 4, tzinfo=TZ)
        end = start + timedelta(days=2)
        assert len(await detail.async_get_events(hass, start, end)) == 4
        events = await daily.async_get_events(hass, start, end)
        assert len(events) == 2 and all(e.all_day for e in events)
        a, b = events
        assert a.start == date(2027, 1, 4) and a.end == date(2027, 1, 5)
        assert a.summary == "Tanuló fixture órarendje"
        assert a.description.index("08:00") < a.description.index("10:00")
        assert "Tanár fixture" in a.description and "Helyettes fixture" in a.description
        assert "pontos időpont nélkül" in a.description and "Téma fixture" in a.description
        assert "Ének-zene" not in a.description and "Ének-zene" in b.description
        assert original[0].summary == "Matematika" and len(original) == 4
        # A date range touching one event boundary must not include that day.
        only_tuesday = await daily.async_get_events(hass, end - timedelta(days=1), end)
        assert only_tuesday == [b]
        # Partial-day overlap should return the all-day event.
        assert await daily.async_get_events(hass, start + timedelta(hours=12), start + timedelta(hours=13)) == [a]
        with patch.object(dt_util, "now", return_value=start+timedelta(hours=12)):
            assert daily.event == a
        with patch.object(dt_util, "now", return_value=end):
            assert daily.event is None
        assert {"description", "message"} <= daily._unrecorded_attributes


async def test_profile_isolation_and_missing_data(hass):
    with patch.object(dt_util, "DEFAULT_TIME_ZONE", TZ):
        entry1 = MockConfigEntry(domain=DOMAIN, title="Fixture1", data={})
        entry2 = MockConfigEntry(domain=DOMAIN, title="Fixture2", data={})
        one = KretaDailyCalendarEntity(entry1, runtime([fixture_event(4, 8, "Matematika")], "Fixture A"))
        two = KretaDailyCalendarEntity(entry2, runtime([fixture_event(4, 9, "Irodalom")], "Fixture B"))
        start = datetime(2027, 1, 4, tzinfo=TZ)
        end = start + timedelta(days=1)
        a = (await one.async_get_events(hass, start, end))[0]
        b = (await two.async_get_events(hass, start, end))[0]
        assert a.summary != b.summary and one.unique_id != two.unique_id
        assert "Irodalom" not in a.description and "Matematika" not in b.description
        one.registry_entry = SimpleNamespace(name="Helyi rövid név")
        assert (await one.async_get_events(hass, start, end))[0].summary == "Helyi rövid név"
        one.coordinator.data = None
        assert await one.async_get_events(hass, start, end) == []
        assert one.event is None


async def test_real_calendar_service_and_registry_on_fresh_update(hass, hass_client):
    """Actual HA entry setup and service calls, existing and newly added children."""
    entry_a = MockConfigEntry(domain=DOMAIN, title="Fixture A", data={
        "klik_id": "fixture_school", "user_id": "fixture_a", "password": "fixture",
    })
    entry_b = MockConfigEntry(domain=DOMAIN, title="Fixture B", data={
        "klik_id": "fixture_school", "user_id": "fixture_b", "password": "fixture",
    })
    entry_a.add_to_hass(hass)
    entry_b.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "calendar", DOMAIN, f"{entry_a.entry_id}_calendar", config_entry=entry_a,
        suggested_object_id="fixture_existing_timetable",
    )
    old_id = old.entity_id
    assert old.hidden_by is None

    async def first_refresh(self):
        label = "Fixture A" if self.config_entry.entry_id == entry_a.entry_id else "Fixture B"
        events = [fixture_event(4, 8, "Matematika"), fixture_event(4, 9, "Matematika")] if label == "Fixture A" else [fixture_event(4, 10, "Irodalom")]
        now = datetime(2027, 1, 4, tzinfo=TZ)
        self.data = KretaCoordinatorData(
            profile=StudentProfile(label, None, None, None, None, None, "Fixture school", None),
            events=events, lessons_count=len(events), tests_count=0, range_start=now,
            range_end=now+timedelta(days=7), payload_json="{}", compact_payload_json="{}",
            grades=[], grades_json="{}", homework=[], homework_json="{}",
            school_year_calendar=[], school_year_json="{}", last_success=now,
        )

    with patch.object(dt_util, "DEFAULT_TIME_ZONE", TZ), patch(
        "custom_components.kreta.PLATFORMS", [Platform.CALENDAR]
    ), patch(
        "custom_components.kreta.coordinator.KretaDataUpdateCoordinator.async_config_entry_first_refresh",
        new=first_refresh,
    ):
        assert await hass.config_entries.async_setup(entry_a.entry_id)
        await hass.async_block_till_done()
        details = [registry.async_get_entity_id("calendar", DOMAIN, f"{e.entry_id}_calendar") for e in [entry_a, entry_b]]
        daily = [registry.async_get_entity_id("calendar", DOMAIN, f"{e.entry_id}_calendar_daily_summary") for e in [entry_a, entry_b]]
        assert details[0] == old_id
        assert registry.async_get(details[0]).hidden_by is None
        assert registry.async_get(details[1]).hidden_by == er.RegistryEntryHider.INTEGRATION
        assert all(registry.async_get(e).disabled_by is None for e in details + daily)
        assert all(registry.async_get(e).hidden_by is None for e in daily)
        assert all(hass.states.get(e) is not None for e in details + daily)
        response = await hass.services.async_call(
            "calendar", "get_events", target={"entity_id": details + daily},
            service_data={"start_date_time": "2027-01-04T00:00:00+01:00",
                          "end_date_time": "2027-01-05T00:00:00+01:00"},
            blocking=True, return_response=True,
        )
        assert len(response[details[0]]["events"]) == 2
        assert len(response[details[1]]["events"]) == 1
        assert response[details[1]]["events"][0]["summary"] == "Irodalom"
        for idx, subject in [(0, "Matematika"), (1, "Irodalom")]:
            assert len(response[daily[idx]]["events"]) == 1
            event = response[daily[idx]]["events"][0]
            assert event["start"] == "2027-01-04" and event["end"] == "2027-01-05"
            assert subject in event["description"]
            assert ("Irodalom" if idx == 0 else "Matematika") not in event["description"]
            assert hass.states.get(daily[idx]).attributes["calendar_type"] == "daily_timetable_summary"

        client = await hass_client()
        async with client.get("/api/calendars") as result:
            assert result.status == 200
            assert set(details + daily).issubset({row["entity_id"] for row in await result.json()})
        for entity_id, expected in [(details[0], 2), (details[1], 1), (daily[0], 1), (daily[1], 1)]:
            async with client.get(f"/api/calendars/{entity_id}", params={
                "start": "2027-01-04T00:00:00+01:00", "end": "2027-01-05T00:00:00+01:00"
            }) as result:
                assert result.status == 200
                events = await result.json()
                assert len(events) == expected
                if entity_id in daily:
                    assert events[0]["start"]["date"] == "2027-01-04"
                    assert events[0]["end"]["date"] == "2027-01-05"
