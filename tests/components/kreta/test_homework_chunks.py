"""Homework requests respect KRÉTA's three-week API window and fail safely."""

from datetime import date, datetime, timedelta
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kreta.api.client import HomeworkHttpError, KretaApiClient
from custom_components.kreta.api.exceptions import (
    ApiResponseError,
    CannotConnectError,
    InvalidAuthError,
    KretaApiError,
)
from custom_components.kreta.api.models import Grade, MergedCalendarEvent, StudentProfile
from custom_components.kreta.api.storage import MemoryTokenStore
from custom_components.kreta.const import DOMAIN
from custom_components.kreta.coordinator import KretaDataUpdateCoordinator

START = date(2027, 1, 4)
END = date(2027, 1, 31)
TZ = ZoneInfo("Europe/Budapest")


def _client():
    return KretaApiClient(
        session=SimpleNamespace(request=AsyncMock()),
        klik_id="fixture_school",
        user_id="fixture_user",
        password="fixture_password",
        token_store=MemoryTokenStore(),
    )


def _homework(uid, deadline, subject="Matematika"):
    return {
        "Uid": uid,
        "TantargyNeve": subject,
        "Szoveg": "Fixture homework text",
        "HataridoDatuma": deadline,
        "RogzitesIdopontja": "2027-01-04",
    }


def _entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Fixture pupil",
        data={
            "klik_id": "fixture_school",
            "user_id": "fixture_user",
            "password": "fixture_password",
            "lookahead_weeks": 4,
            "refresh_hours": 12,
        },
    )
    entry.add_to_hass(hass)
    return entry


def _profile():
    return StudentProfile("Fixture pupil", None, None, None, None, None, "Fixture school", None)


def _lesson():
    start = datetime(2027, 1, 25, 8, tzinfo=TZ)
    return MergedCalendarEvent(
        uid="fixture_lesson", start=start, end=start + timedelta(minutes=45),
        summary="Matematika", description=None, location=None,
        lesson_index=1, subject_name="Matematika", exam=None, source="lesson",
    )


def _grade():
    return Grade(START, "Matematika", "Évközi jegy", "5", "Fixture topic", 100)


async def test_four_weeks_chunks_nonoverlap_and_dedup_only_stable_uid():
    client = _client()
    same = _homework("stable-id", "2027-01-24")
    no_uid = _homework(None, "2027-01-26", "Irodalom")
    client._async_get_json = AsyncMock(side_effect=[
        [same, _homework("earlier", "2027-01-08"), no_uid],
        [same, _homework("distinct-id", "2027-01-24"), _homework("last", "2027-01-31"), no_uid],
    ])

    records = await client.async_get_homework(START, END)

    assert client._async_get_json.await_args_list == [
        call("Sajat/HaziFeladatok", params={"datumTol": "2027-01-04", "datumIg": "2027-01-24"}),
        call("Sajat/HaziFeladatok", params={"datumTol": "2027-01-25", "datumIg": "2027-01-31"}),
    ]
    assert [r.due_date.isoformat() for r in records] == [
        "2027-01-08", "2027-01-24", "2027-01-24", "2027-01-26", "2027-01-26", "2027-01-31"
    ]
    assert records[1].as_dict() == records[2].as_dict()
    assert records[3].as_dict() == records[4].as_dict()
    assert "Uid" not in records[0].as_dict()


async def test_empty_success_distinct_from_failed_later_chunk():
    client = _client()
    client._async_get_json = AsyncMock(side_effect=[[], []])
    assert await client.async_get_homework(START, END) == []
    client._async_get_json = AsyncMock(side_effect=[
        [_homework("earlier", "2027-01-08")], HomeworkHttpError(400)
    ])
    with pytest.raises(HomeworkHttpError, match="Homework HTTP 400"):
        await client.async_get_homework(START, END)
    assert client._async_get_json.await_count == 2


@pytest.mark.parametrize("payload", [{"invalid": []}, [None], [{"Uid": "no-deadline"}], [_homework("bad", 123)]])
async def test_malformed_homework_is_not_false_empty(payload):
    client = _client()
    client._async_get_json = AsyncMock(return_value=payload)
    with pytest.raises(ApiResponseError):
        await client.async_get_homework(START, END)


async def test_homework_http_error_does_not_read_sensitive_body():
    client = _client()
    response = SimpleNamespace(status=400, text=AsyncMock(return_value="secret fixture body"), release=Mock())
    client._session.request.return_value = response
    client.async_authenticate = AsyncMock()
    with pytest.raises(HomeworkHttpError) as err:
        await client.async_get_homework(START, END)
    assert err.value.status == 400
    assert "secret fixture body" not in str(err.value)
    response.text.assert_not_awaited()
    response.release.assert_called_once()


@pytest.mark.parametrize("failure", [HomeworkHttpError(400), ApiResponseError("fixture"), CannotConnectError("fixture"), KretaApiError("fixture"), TimeoutError()])
async def test_homework_failure_is_optional_and_not_partial(hass, failure):
    entry = _entry(hass)
    client = _client()
    client.async_get_student_profile = AsyncMock(return_value=_profile())
    client.async_get_lessons = AsyncMock(return_value=[_lesson()])
    client.async_get_announced_tests = AsyncMock(return_value=[])
    client.async_get_grades = AsyncMock(return_value=[_grade()])
    client.async_get_school_year_calendar = AsyncMock(return_value=[])
    client.async_get_inbox = AsyncMock(return_value=[])
    client.async_get_ongoing_cases = AsyncMock(return_value=[])
    client.async_get_office_hours = AsyncMock(return_value=[])
    client._async_get_json = AsyncMock(side_effect=[[_homework("earlier", "2027-01-08")], failure])
    with patch("custom_components.kreta.coordinator._start_of_current_week", return_value=START):
        coordinator = KretaDataUpdateCoordinator(hass, entry, client)
        data = await coordinator._async_update_data()
    client.async_get_lessons.assert_awaited_once_with(START, END)
    assert data.events[0].summary == "Matematika"
    assert data.grades and data.grades[0].value == "5"
    assert data.homework is None and data.homework_error
    assert "fixture" not in data.homework_error
    homework_json = json.loads(data.homework_json)
    assert homework_json == {"range_start": START.isoformat(), "range_end": END.isoformat(), "homework": None, "status": "error", "error": data.homework_error}
    assert coordinator.last_error_message is None
    # A true core authentication failure still causes reauthentication.
    client.async_get_student_profile.side_effect = InvalidAuthError("core auth fixture")
    with pytest.raises(ConfigEntryAuthFailed):
        await coordinator._async_update_data()


async def test_actual_first_config_entry_setup_with_failed_second_chunk(hass, hass_client):
    entry = _entry(hass)
    with (
        patch("custom_components.kreta.coordinator._start_of_current_week", return_value=START),
        patch.object(KretaApiClient, "async_get_student_profile", AsyncMock(return_value=_profile())),
        patch.object(KretaApiClient, "async_get_lessons", AsyncMock(return_value=[_lesson()])),
        patch.object(KretaApiClient, "async_get_announced_tests", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "async_get_grades", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "async_get_school_year_calendar", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "async_get_inbox", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "async_get_ongoing_cases", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "async_get_office_hours", AsyncMock(return_value=[])),
        patch.object(KretaApiClient, "_async_get_json", AsyncMock(side_effect=[[_homework("earlier", "2027-01-08")], HomeworkHttpError(400)])),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        runtime = hass.data[DOMAIN][entry.entry_id]
        assert runtime.coordinator.last_update_success
        assert runtime.coordinator.data.homework is None
        assert json.loads(runtime.coordinator.data.homework_json)["status"] == "error"
        registry = er.async_get(hass)
        for role in ("homework_json", "upcoming_homework"):
            entity = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{role}")
            state = hass.states.get(entity)
            assert state.state == "unknown"
            assert state.attributes["status"] == "error"
            assert "HTTP 400" in state.attributes["error"]
        profile = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_profile")
        roles = hass.states.get(profile).attributes["dashboard_entities"]
        assert {"school_day", "school_day_tomorrow", "exam_day", "exam_day_tomorrow"} <= roles.keys()
        eid = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, f"{entry.entry_id}_calendar")
        client = await hass_client()
        response = await client.get(f"/api/calendars/{eid}?start=2027-01-25T00:00:00Z&end=2027-01-26T00:00:00Z")
        assert response.status == 200
        calendar = await response.json()
        assert len(calendar) == 1 and calendar[0]["summary"] == "Matematika"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("weeks", [1,2,3,4])
async def test_exact_week_boundaries_no_gap_or_overlap(weeks):
    client=_client()
    client._async_get_json=AsyncMock(return_value=[])
    start=START
    end=start+timedelta(days=7*weeks-1)
    assert await client.async_get_homework(start,end)==[]
    ranges=[]
    for req in client._async_get_json.await_args_list:
        params=req.kwargs["params"]
        a=date.fromisoformat(params["datumTol"])
        b=date.fromisoformat(params["datumIg"])
        assert 0 <= (b-a).days <= 20
        ranges.append((a,b))
    assert ranges[0][0]==start and ranges[-1][1]==end
    assert all(prev[1]+timedelta(days=1)==nxt[0] for prev,nxt in zip(ranges,ranges[1:]))
    assert len(ranges)==(2 if weeks==4 else 1)


@pytest.mark.parametrize("failure",[InvalidAuthError("auth fixture"),HomeworkHttpError(401),HomeworkHttpError(403)])
async def test_explicit_homework_auth_failure_reauthenticates_entry(hass,failure):
    entry = _entry(hass)
    client = _client()
    client.async_get_student_profile = AsyncMock(return_value=_profile())
    client.async_get_lessons = AsyncMock(return_value=[_lesson()])
    client.async_get_announced_tests = AsyncMock(return_value=[])
    client.async_get_grades = AsyncMock(return_value=[_grade()])
    client.async_get_school_year_calendar = AsyncMock(return_value=[])
    client.async_get_homework = AsyncMock(side_effect=failure)
    coordinator=KretaDataUpdateCoordinator(hass,entry,client)
    with pytest.raises(ConfigEntryAuthFailed) as err:
        await coordinator._async_update_data()
    assert err.value.translation_key=="authentication_failed"
    assert coordinator.last_error_time is not None


@pytest.mark.parametrize("status", [401,403])
async def test_homework_repeated_http_auth_failure_remains_invalid_auth(status):
    client=_client()
    response=SimpleNamespace(status=status,text=AsyncMock(return_value="secret fixture body"),release=Mock())
    client._session.request.return_value=response
    client.async_authenticate=AsyncMock()
    client.async_reauthenticate=AsyncMock()
    with pytest.raises(InvalidAuthError):
        await client.async_get_homework(START,END)
    client.async_reauthenticate.assert_awaited_once()
    assert response.release.call_count==2
    response.text.assert_not_awaited()
