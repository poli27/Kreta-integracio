"""HA registry and translation integration tests; all accounts are synthetic."""
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
import json

import pytest
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, translation
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kreta.api.models import MergedCalendarEvent, StudentProfile
from custom_components.kreta.const import DOMAIN
from custom_components.kreta.coordinator import KretaCoordinatorData

TZ = ZoneInfo("Europe/Budapest")
ROOT = Path(__file__).resolve().parents[3] / "custom_components" / "kreta"
ROLE_MAP = {
 "sensor": {
  "json": "timetable_json", "compact_json": "compact_timetable_json", "last_refresh": "last_refresh",
  "update_status": "update_status", "grades_json": "grades_json", "new_grades": "new_grades",
  "homework_json": "homework_json", "upcoming_homework": "upcoming_homework",
  "school_year_json": "school_year_calendar_json", "next_school_event": "next_school_year_event",
  "profile": "profile", "inbox": "inbox", "ongoing_cases": "ongoing_cases", "office_hours": "office_hours",
 },
 "binary_sensor": {
  "school_day": "is_school_day", "school_day_tomorrow": "is_school_day_tomorrow",
  "exam_day": "is_exam_day", "exam_day_tomorrow": "is_exam_day_tomorrow",
 },
 "calendar": {"calendar": "timetable", "calendar_daily_summary": "napi_orarend"},
 "button": {"refresh": "refresh"},
}


def fixture_entry(hass):
    entry = MockConfigEntry(
        domain=DOMAIN, title="Fixture Student (fixture_school)",
        data={"klik_id": "fixture_school", "user_id": "fixture_user", "password": "fixture",
              "refresh_hours": 12, "lookahead_weeks": 2},
    )
    entry.add_to_hass(hass)
    return entry


async def first_refresh(self):
    """Provide one lesson without making an external connection."""
    now = datetime(2027,1,4,8,tzinfo=TZ)
    lesson = MergedCalendarEvent(
        uid="fixture", start=now, end=now+timedelta(minutes=45), summary="Matematika",
        description=None, location=None, lesson_index=1, subject_name="Matematika",
        exam=None, source="lesson", teacher_name="Fixture teacher",
    )
    self.data = KretaCoordinatorData(
        profile=StudentProfile("Fixture Student",None,None,None,None,None,"Fixture school",None),
        events=[lesson], lessons_count=1, tests_count=0, range_start=now,
        range_end=now+timedelta(days=7), payload_json="{}", compact_payload_json="{}",
        grades=[], grades_json="{}", homework=[], homework_json="{}",
        school_year_calendar=[], school_year_json="{}", last_success=now,
        inbox=[], ongoing_cases=[], office_hours=[],
    )


@pytest.mark.parametrize("language", ["hu","en","de"])
async def test_real_entity_registry_locale_and_initial_dashboard_roles(hass, language):
    """Run the actual entry setup with all platforms, no manual refresh."""
    hass.config.language = language
    entry = fixture_entry(hass)
    with patch(
        "custom_components.kreta.coordinator.KretaDataUpdateCoordinator.async_config_entry_first_refresh",
        new=first_refresh,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    registry = er.async_get(hass)
    catalog = json.loads((ROOT / "translations" / ("hu.json" if language=="hu" else "en.json")).read_text())
    for domain,roles in ROLE_MAP.items():
        for role,old_suffix in roles.items():
            eid = registry.async_get_entity_id(domain,DOMAIN,f"{entry.entry_id}_{role}")
            assert eid == f"{domain}.fixture_student_{old_suffix}", (domain,role,eid)
            registered = registry.async_get(eid)
            assert registered.translation_key == role
            assert registered.original_name == catalog["entity"][domain][role]["name"], (domain,role,registered.original_name)
    profile_id = registry.async_get_entity_id("sensor",DOMAIN,f"{entry.entry_id}_profile")
    roles = hass.states.get(profile_id).attributes["dashboard_entities"]
    assert set(roles) == set(ROLE_MAP["sensor"]) | set(ROLE_MAP["binary_sensor"]) | {"calendar","refresh"}
    for role in ROLE_MAP["binary_sensor"]:
        assert roles[role] == registry.async_get_entity_id("binary_sensor",DOMAIN,f"{entry.entry_id}_{role}")
    assert roles["calendar"] == registry.async_get_entity_id("calendar",DOMAIN,f"{entry.entry_id}_calendar")
    # Keep raw unit and status machine states; localized frontend transforms only presentation.
    for role,raw in {"compact_json":"days","new_grades":"grades","upcoming_homework":"items"}.items():
        eid = roles[role]
        assert hass.states.get(eid).attributes["unit_of_measurement"] == raw
    assert hass.states.get(roles["update_status"]).state == "ok"

    dev = dr.async_get(hass).async_get_device(identifiers={(DOMAIN,entry.entry_id)})
    assert dev.model == ("Tanulói fiók" if language=="hu" else "Pupil account")
    assert dev.manufacturer == ("Nem hivatalos KRÉTA-integráció" if language=="hu" else "Unofficial KRÉTA integration")
    assert dev.configuration_url == "https://github.com/poli27/Kreta-integracio"
    assert dev.area_id is None
    translations = await translation.async_get_translations(hass, language, "entity", {DOMAIN})
    prefix = "component.kreta.entity.sensor"
    assert translations[f"{prefix}.update_status.state.ok"] == ("Sikeres" if language=="hu" else "Successful")
    assert translations[f"{prefix}.compact_json.unit_of_measurement"] == ("nap" if language=="hu" else "days")
    assert translations[f"{prefix}.new_grades.unit_of_measurement"] == ("jegy" if language=="hu" else "grades")
    assert translations[f"{prefix}.upcoming_homework.unit_of_measurement"] == ("feladat" if language=="hu" else "items")
    flow_strings = await translation.async_get_translations(hass, language, "config", {DOMAIN})
    assert flow_strings["component.kreta.config.step.user.title"] == ("KRÉTA beállítása" if language=="hu" else "Set up KRÉTA")


async def test_upgrade_preserves_ids_user_name_and_area(hass):
    hass.config.language="hu"
    entry=fixture_entry(hass)
    registry=er.async_get(hass)
    old=registry.async_get_or_create(
        "sensor",DOMAIN,f"{entry.entry_id}_grades_json", config_entry=entry,
        suggested_object_id="existing_fixture_grades", original_name="Grades JSON",
    )
    registry.async_update_entity(old.entity_id,name="Saját jegyek")
    old_calendar=registry.async_get_or_create(
        "calendar",DOMAIN,f"{entry.entry_id}_calendar",config_entry=entry,
        suggested_object_id="existing_fixture_timetable",original_name="Timetable",
    )
    devices=dr.async_get(hass)
    prior=devices.async_get_or_create(config_entry_id=entry.entry_id,identifiers={(DOMAIN,entry.entry_id)},
        name="Fixture Student",manufacturer="Unofficial Kreta Integration",model="Pupil account",
        configuration_url="https://github.com/major/kreta-homeassistant")
    area=ar.async_get(hass).async_get_or_create("Education")
    devices.async_update_device(prior.id,area_id=area.id)
    with patch(
        "custom_components.kreta.coordinator.KretaDataUpdateCoordinator.async_config_entry_first_refresh",
        new=first_refresh,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    updated=registry.async_get(old.entity_id)
    assert updated.name == "Saját jegyek" and updated.original_name == "Jegyek (JSON)"
    assert updated.translation_key == "grades_json"
    assert registry.async_get_entity_id("calendar",DOMAIN,f"{entry.entry_id}_calendar") == old_calendar.entity_id
    assert registry.async_get(old_calendar.entity_id).hidden_by is None
    dev=devices.async_get_device(identifiers={(DOMAIN,entry.entry_id)})
    assert dev.id==prior.id and dev.area_id==area.id and dev.model=="Tanulói fiók"
    assert dev.configuration_url == "https://github.com/poli27/Kreta-integracio"
    assert ar.async_get(hass).async_get_area(area.id).name == "Education"


def test_translation_catalog_and_no_runtime_demo():
    en=json.loads((ROOT/"translations/en.json").read_text())
    hu=json.loads((ROOT/"translations/hu.json").read_text())
    assert en==json.loads((ROOT/"strings.json").read_text())
    for domain,roles in ROLE_MAP.items():
        assert set(en["entity"][domain]) == set(hu["entity"][domain]) == set(roles)
    def paths(obj, prefix=()):
        if isinstance(obj,dict):
            return {p for k,v in obj.items() for p in paths(v,prefix+(k,))}
        return {prefix}
    assert paths(en) == paths(hu)
    for path in ROOT.rglob("*"):
        if path.suffix in {".js",".py",".yaml",".json"}:
            s=path.read_text().casefold()
            assert not any(key in s for key in ("kreta_demo","test_profile","demo_mode","fiktív gyermek"))


async def test_homework_dashboard_failure_and_valid_empty_are_distinct(hass):
    """Render the bundled Jinja views using HA's actual template implementation."""
    from homeassistant.helpers.template import Template

    config=json.loads((ROOT/"frontend/dashboard.yaml").read_text())
    def content(obj):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k=="content" and isinstance(v,str) and "p.get('homework', [])" in v:
                    yield v
                else:
                    yield from content(v)
        elif isinstance(obj,list):
            for item in obj:
                yield from content(item)
    cards=list(content(config))
    assert len(cards)==3
    entity="sensor.fixture_homework_json"
    for state,payload,expected,not_expected in (
        ("unknown",{"homework":None,"status":"error","error":"fixture"},"A házi feladatok jelenleg nem érhetők el","Nincs "),
        ("0",{"homework":[],"status":"ok"},"Nincs ","A házi feladatok jelenleg nem érhetők el"),
    ):
        hass.states.async_set(entity,state,{"homework_json":json.dumps(payload)})
        for card in cards:
            rendered=Template(card.replace("__KRETA_ROLE_homework_json__",entity),hass).async_render()
            assert expected in rendered and not_expected not in rendered


async def test_profile_roles_are_republished_when_binary_platform_registers_last(hass):
    """Force the observed registration ordering rather than relying on timing."""
    import asyncio
    from homeassistant.const import EVENT_STATE_CHANGED
    from homeassistant.core import callback
    from custom_components.kreta import binary_sensor

    entry=fixture_entry(hass)
    profile_ready=asyncio.Event()
    first_roles=[]
    expected={"school_day","school_day_tomorrow","exam_day","exam_day_tomorrow"}

    @callback
    def profile_state_written(event):
        state=event.data.get("new_state")
        if state is not None and state.entity_id=="sensor.fixture_student_profile":
            if not first_roles:
                first_roles.append(dict(state.attributes.get("dashboard_entities",{})))
            profile_ready.set()

    unsub=hass.bus.async_listen(EVENT_STATE_CHANGED,profile_state_written)
    original=binary_sensor.async_setup_entry

    async def delayed_binary_setup(*args):
        await asyncio.wait_for(profile_ready.wait(), timeout=5)
        await original(*args)

    try:
        with patch(
            "custom_components.kreta.coordinator.KretaDataUpdateCoordinator.async_config_entry_first_refresh",
            new=first_refresh,
        ), patch.object(binary_sensor,"async_setup_entry",new=delayed_binary_setup):
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
        assert first_roles and not expected.intersection(first_roles[0])
        final=hass.states.get("sensor.fixture_student_profile").attributes["dashboard_entities"]
        assert expected <= final.keys()
    finally:
        unsub()
