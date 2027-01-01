"""Data coordinator for Kreta."""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api.client import HomeworkHttpError, KretaApiClient
from .api.averages import weighted_grade_summary
from .api.eadmin import EAdminReadError, error_label
from .api.exceptions import ApiResponseError, CannotConnectError, InvalidAuthError, KretaApiError
from .api.models import (
    AnnouncedTest,
    Grade,
    HomeworkItem,
    MergedCalendarEvent,
    SchoolYearMilestone,
    StudentProfile,
)
from .const import (
    CONF_LOOKAHEAD_WEEKS,
    CONF_REFRESH_HOURS,
    CONF_USER_ID,
    DEFAULT_LOOKAHEAD_WEEKS,
    DEFAULT_REFRESH_HOURS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class KretaCoordinatorData:
    """Normalized coordinator payload."""

    profile: StudentProfile
    events: list[MergedCalendarEvent]
    lessons_count: int
    tests_count: int
    range_start: datetime
    range_end: datetime
    payload_json: str
    compact_payload_json: str
    grades: list[Grade]
    grades_json: str
    homework: list[HomeworkItem] | None
    homework_json: str
    school_year_calendar: list[SchoolYearMilestone]
    school_year_json: str
    last_success: datetime
    inbox: list[dict] | None = None
    ongoing_cases: list[dict] | None = None
    inbox_error: str | None = None
    cases_error: str | None = None
    office_hours: list[dict] | None = None
    office_error: str | None = None
    homework_error: str | None = None


def _start_of_current_week() -> date:
    """Return the Monday of the current week."""
    today = dt_util.now().date()
    return today - timedelta(days=today.weekday())


def _event_sort_key(event: MergedCalendarEvent) -> tuple[datetime, datetime, str]:
    """Sort merged events deterministically."""
    return (event.start, event.end, event.uid)


def merge_lessons_and_tests(
    lessons: list[MergedCalendarEvent],
    tests: list[AnnouncedTest],
) -> list[MergedCalendarEvent]:
    """Merge tests into lessons when a stable correlation exists."""
    merged: list[MergedCalendarEvent] = []
    used_test_indexes: set[int] = set()
    # Exact repeated API objects should never create duplicate events.
    lessons = list({(lesson.uid, lesson.start, lesson.end, lesson.subject_name,
                     lesson.location, lesson.teacher_name, lesson.substitute_teacher_name): lesson
                    for lesson in lessons}.values())
    tests = list({(test.test_date, test.announced_date, test.subject_name.casefold(),
                   test.lesson_index, test.theme, test.mode, test.teacher_name): test
                  for test in tests}.values())

    def candidate_lessons(test: AnnouncedTest) -> list[MergedCalendarEvent]:
        return [lesson for lesson in lessons
                if test.test_date == lesson.start.date()
                and (test.lesson_index is None or lesson.lesson_index == test.lesson_index)
                and (test.subject_name and lesson.subject_name
                     and test.subject_name.casefold() == lesson.subject_name.casefold())]

    for lesson in lessons:
        matching_test: AnnouncedTest | None = None
        for index, announced_test in enumerate(tests):
            if index in used_test_indexes:
                continue
            if announced_test.test_date != lesson.start.date():
                continue
            if (
                announced_test.lesson_index is not None
                and lesson.lesson_index is not None
                and announced_test.lesson_index != lesson.lesson_index
            ):
                continue
            if (
                announced_test.subject_name
                and lesson.subject_name
                and announced_test.subject_name.casefold() != lesson.subject_name.casefold()
            ):
                continue
            candidates = candidate_lessons(announced_test)
            if len(candidates) != 1 or candidates[0] is not lesson:
                continue
            matching_test = announced_test
            used_test_indexes.add(index)
            break

        if matching_test is None:
            merged.append(lesson)
            continue

        description_parts = [lesson.description]
        description_parts.append(
            "\n".join(
                part
                for part in (
                    "Bejelentett számonkérés",
                    f"Téma: {matching_test.theme}" if matching_test.theme else None,
                    f"Mód: {matching_test.mode}" if matching_test.mode else None,
                    (
                        f"Rögzítő tanár: {matching_test.teacher_name}"
                        if matching_test.teacher_name
                        else None
                    ),
                )
                if part
            )
        )
        merged.append(
            MergedCalendarEvent(
                uid=lesson.uid,
                start=lesson.start,
                end=lesson.end,
                summary=lesson.summary,
                description="\n\n".join(part for part in description_parts if part),
                location=lesson.location,
                lesson_index=lesson.lesson_index,
                subject_name=lesson.subject_name,
                exam=matching_test,
                source="lesson_with_exam",
                teacher_name=lesson.teacher_name,
                substitute_teacher_name=lesson.substitute_teacher_name,
            )
        )

    for index, announced_test in enumerate(tests):
        if index in used_test_indexes:
            continue
        start = dt_util.as_local(
            datetime.combine(
                announced_test.test_date,
                time(hour=0, minute=0, tzinfo=dt_util.DEFAULT_TIME_ZONE),
            )
        )
        end = start + timedelta(days=1)
        description = "\n".join(
            part
            for part in (
                "Önálló számonkérés esemény",
                f"Téma: {announced_test.theme}" if announced_test.theme else None,
                f"Mód: {announced_test.mode}" if announced_test.mode else None,
                (
                    f"Rögzítő tanár: {announced_test.teacher_name}"
                    if announced_test.teacher_name
                    else None
                ),
            )
            if part
        )
        merged.append(
            MergedCalendarEvent(
                uid=f"exam-{announced_test.test_date.isoformat()}-{index}",
                start=start,
                end=end,
                summary=f"Számonkérés - {announced_test.subject_name}",
                description=description,
                location=None,
                lesson_index=announced_test.lesson_index,
                subject_name=announced_test.subject_name,
                exam=announced_test,
                source="exam_only",
            )
        )

    merged.sort(key=_event_sort_key)
    return merged


class KretaDataUpdateCoordinator(DataUpdateCoordinator[KretaCoordinatorData]):
    """Coordinator for Kreta data."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: ConfigEntry,
        client: KretaApiClient,
    ) -> None:
        """Initialize the coordinator."""
        self.client = client
        self.config_entry = config_entry
        self.last_error_message: str | None = None
        self.last_error_time: datetime | None = None
        refresh_hours = config_entry.options.get(
            CONF_REFRESH_HOURS,
            config_entry.data.get(CONF_REFRESH_HOURS, DEFAULT_REFRESH_HOURS),
        )
        super().__init__(
            hass,
            logger=_LOGGER,
            name=f"{DOMAIN}_{config_entry.entry_id}",
            update_interval=timedelta(hours=refresh_hours),
            config_entry=config_entry,
        )

    async def _async_update_data(self) -> KretaCoordinatorData:
        """Fetch and normalize Kreta data."""
        lookahead_weeks = self.config_entry.options.get(
            CONF_LOOKAHEAD_WEEKS,
            self.config_entry.data.get(CONF_LOOKAHEAD_WEEKS, DEFAULT_LOOKAHEAD_WEEKS),
        )

        week_start = _start_of_current_week()
        week_end = week_start + timedelta(weeks=lookahead_weeks) - timedelta(days=1)
        range_start = dt_util.as_local(
            datetime.combine(week_start, time.min, tzinfo=dt_util.DEFAULT_TIME_ZONE)
        )
        range_end = dt_util.as_local(
            datetime.combine(week_end, time.max, tzinfo=dt_util.DEFAULT_TIME_ZONE)
        )

        _LOGGER.info(
            "Fetching Kreta data (%s → %s, %d-week lookahead)",
            week_start,
            week_end,
            lookahead_weeks,
        )

        grades_end = dt_util.now().date()
        grades_start = date(grades_end.year - (grades_end.month < 9), 9, 1)

        try:
            profile = await self.client.async_get_student_profile()
            lessons = await self.client.async_get_lessons(week_start, week_end)
            tests = await self.client.async_get_announced_tests(week_start, week_end)
            grades = []
            grade_cursor = grades_start
            while grade_cursor <= grades_end:
                grade_chunk_end = min(grade_cursor + timedelta(days=27), grades_end)
                grades.extend(await self.client.async_get_grades(grade_cursor, grade_chunk_end))
                grade_cursor = grade_chunk_end + timedelta(days=1)
            school_year_calendar = await self.client.async_get_school_year_calendar()
        except InvalidAuthError as err:
            self.last_error_message = str(err)
            self.last_error_time = dt_util.utcnow()
            raise ConfigEntryAuthFailed(
                "KRÉTA authentication failed", translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from err
        except CannotConnectError as err:
            self.last_error_message = str(err)
            self.last_error_time = dt_util.utcnow()
            raise UpdateFailed(str(err)) from err
        except KretaApiError as err:
            self.last_error_message = str(err)
            self.last_error_time = dt_util.utcnow()
            raise UpdateFailed(str(err)) from err

        # Homework is optional. A failed chunk cannot be interpreted as an empty
        # list, and must not unload otherwise working timetable and grade data.
        homework: list[HomeworkItem] | None = None
        homework_error = None
        try:
            homework = await self.client.async_get_homework(week_start, week_end)
        except HomeworkHttpError as err:
            if err.status in {401, 403}:
                self.last_error_message = "KRÉTA homework authentication rejected"
                self.last_error_time = dt_util.utcnow()
                raise ConfigEntryAuthFailed(
                    "KRÉTA authentication failed", translation_domain=DOMAIN,
                    translation_key="authentication_failed",
                ) from err
            homework_error = error_label(str(err.status)) + f" (HTTP {err.status})"
        except InvalidAuthError as err:
            self.last_error_message = str(err)
            self.last_error_time = dt_util.utcnow()
            raise ConfigEntryAuthFailed(
                "KRÉTA authentication failed", translation_domain=DOMAIN,
                translation_key="authentication_failed",
            ) from err
        except ApiResponseError:
            homework_error = error_label("schema")
        except (KretaApiError, TimeoutError):
            homework_error = error_label("network")
        if homework_error is not None:
            _LOGGER.warning("Homework data unavailable; core KRÉTA data refreshed")

        # Optional e-Administration must never break core timetable or grade refresh.
        inbox = ongoing_cases = None
        inbox_error = cases_error = None
        try:
            inbox = await self.client.async_get_inbox()
        except EAdminReadError as err:
            inbox_error = error_label(err.code)
        except InvalidAuthError:
            inbox_error = error_label("auth")
        except (KretaApiError, TimeoutError):
            inbox_error = error_label("network")
        try:
            ongoing_cases = await self.client.async_get_ongoing_cases()
        except EAdminReadError as err:
            cases_error = error_label(err.code)
        except InvalidAuthError:
            cases_error = error_label("auth")
        except (KretaApiError, TimeoutError):
            cases_error = error_label("network")

        office_hours = None
        office_error = None
        try:
            office_hours = await self.client.async_get_office_hours(grades_start, date(grades_start.year + 1, 8, 31))
        except EAdminReadError as err:
            office_error = error_label(err.code)
            if err.code.isascii() and err.code.isdigit() and 400 <= int(err.code) <= 599:
                office_error += f" (HTTP {err.code})"
        except InvalidAuthError:
            office_error = error_label("auth")
        except (KretaApiError, TimeoutError):
            office_error = error_label("network")

        merged_events = merge_lessons_and_tests(lessons, tests)

        _LOGGER.info(
            "Kreta data refreshed: %d lessons, %d announced tests → %d calendar events",
            len(lessons),
            len(tests),
            len(merged_events),
        )
        payload = {
            "student": profile.as_dict(),
            "events": [event.as_dict() for event in merged_events],
            "generated_at": dt_util.utcnow().isoformat(),
            "range_start": range_start.isoformat(),
            "range_end": range_end.isoformat(),
            "counts": {"lessons": len(lessons), "tests": len(tests), "events": len(merged_events)},
            "source": {
                "entry_id": self.config_entry.entry_id,
                "klik_id": self.config_entry.data["klik_id"],
                "user_id": self.config_entry.data[CONF_USER_ID],
            },
        }

        days: dict[str, list] = defaultdict(list)
        for event in merged_events:
            days[event.start.date().isoformat()].append(event.as_compact_dict())
        compact_payload = {
            "student": profile.as_dict(),
            "days": dict(days),
            "generated_at": dt_util.utcnow().isoformat(),
            "range_start": range_start.date().isoformat(),
            "range_end": range_end.date().isoformat(),
            "counts": {"lessons": len(lessons), "tests": len(tests), "events": len(merged_events)},
        }

        grades_payload = {
            "range_start": grades_start.isoformat(),
            "range_end": grades_end.isoformat(),
            "grades": [grade.as_dict() for grade in grades],
            "weighted_summary": weighted_grade_summary(grades),
        }
        homework_payload = {
            "range_start": week_start.isoformat(),
            "range_end": week_end.isoformat(),
            "homework": [item.as_dict() for item in homework] if homework is not None else None,
            "status": "ok" if homework is not None else "error",
            **({"error": homework_error} if homework_error else {}),
        }
        school_year_payload = {
            "milestones": [milestone.as_dict() for milestone in school_year_calendar],
        }

        self.last_error_message = None
        self.last_error_time = None
        return KretaCoordinatorData(
            profile=profile,
            events=merged_events,
            lessons_count=len(lessons),
            tests_count=len(tests),
            range_start=range_start,
            range_end=range_end,
            payload_json=json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            compact_payload_json=json.dumps(compact_payload, ensure_ascii=False, separators=(",", ":")),
            grades=grades,
            grades_json=json.dumps(grades_payload, ensure_ascii=False, separators=(",", ":")),
            homework=homework,
            homework_json=json.dumps(homework_payload, ensure_ascii=False, separators=(",", ":")),
            school_year_calendar=school_year_calendar,
            school_year_json=json.dumps(school_year_payload, ensure_ascii=False, separators=(",", ":")),
            last_success=dt_util.utcnow(),
            inbox=inbox,
            ongoing_cases=ongoing_cases,
            inbox_error=inbox_error,
            cases_error=cases_error,
            office_hours=office_hours,
            office_error=office_error,
            homework_error=homework_error,
        )
