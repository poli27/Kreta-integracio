"""Release-specific fixtures; all data is synthetic."""
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock
import pytest
from custom_components.kreta.api.models import Grade, HomeworkItem, AnnouncedTest, MergedCalendarEvent
from custom_components.kreta.api.averages import weighted_grade_summary
from custom_components.kreta.api.eadmin import normalize_office_hours, normalize_messages, plain_message_body, EAdminReadError
from custom_components.kreta.api.client import KretaApiClient, OfficeHoursHttpError
from custom_components.kreta.coordinator import merge_lessons_and_tests

def _grade(value, weight, subject="mat", grade_type="Évközi jegy"):
    return Grade(date(2027, 1, 1), subject, grade_type, value, None, weight)

def test_weighted_averages_no_guess():
    rows=weighted_grade_summary([_grade("5",100),_grade("3",200),_grade("1",0),_grade("59%",200),_grade("39%",200),_grade("1",100,grade_type="Félévi jegy")])
    assert len(rows)==1 and rows[0]["subject_name"]=="Matematika"
    assert rows[0]["grade_average"]==pytest.approx(11/3)
    assert rows[0]["percent_average"]==49
    unknown=weighted_grade_summary([_grade("5",100),_grade("3",None),_grade("59%",200),_grade("39%",None)])[0]
    assert unknown["grade_average"] is None and unknown["percent_average"] is None
    assert unknown["grade_weight_unknown"] and unknown["percent_weight_unknown"]
    assert weighted_grade_summary([_grade("5",0)])[0]["grade_average"] is None

def test_teacher_and_subject():
    now=datetime(2027,1,1,8,tzinfo=timezone.utc)
    e=MergedCalendarEvent("fixture",now,now+timedelta(minutes=45),"körny","text",None,1,"körny",None,"lesson","Teacher fixture","Substitute fixture")
    assert e.as_dict()["subject_name"]=="Környezetismeret"
    assert e.as_compact_dict()["teacher_name"]=="Teacher fixture"
    assert e.as_dict()["substitute_teacher_name"]=="Substitute fixture"
    assert e.uid=="fixture" and e.description=="text"
    assert HomeworkItem("rehab","free text",now.date(),None).subject_name=="Rehabilitáció"
    assert _grade("5",100,"Unknown subject fixture").subject_name=="Unknown subject fixture"

def _lesson(uid,now,index):
    return MergedCalendarEvent(uid,now,now+timedelta(minutes=45),"Matematika","text",None,index,"Matematika",None,"lesson","Teacher fixture")

def test_calendar_dedup_and_ambiguity():
    now=datetime(2027,1,4,8,tzinfo=timezone.utc)
    a=_lesson("a",now,1)
    t=AnnouncedTest(now.date(),None,"mat",None,1,"Fixture test",None)
    events=merge_lessons_and_tests([a,a],[t,t])
    assert len(events)==1 and events[0].exam is t and events[0].teacher_name=="Teacher fixture"
    assert events[0].as_calendar_event().summary.endswith("⚠️")
    b=_lesson("b",now+timedelta(hours=1),2)
    ambiguous=AnnouncedTest(now.date(),None,"mat",None,None,"Other fixture",None)
    events=merge_lessons_and_tests([a,b],[ambiguous,ambiguous])
    assert len(events)==3 and sum(e.source=="exam_only" for e in events)==1
    assert all(e.exam is None for e in events if e.source=="lesson")

def test_office_schema_and_empty():
    assert normalize_office_hours([])==[]
    out=normalize_office_hours([{"Tanar":{"Nev":"Teacher fixture","Uid":"not-exported"},"Fogadoorak":[{"Terem":{"Nev":"Room fixture"},"KezdoIdopont":"2027-01-04T08:00:00+01:00","Idopontok":[{"IsJelentkeztem":False,"Uid":"not-exported"}]}]}])
    assert out[0]["teacher"]=="Teacher fixture" and out[0]["slots"][0]["registered"] is False
    assert "not-exported" not in repr(out)
    with pytest.raises(EAdminReadError): normalize_office_hours({"unexpected":[]})

@pytest.mark.asyncio
async def test_office_http_400_only_fallback():
    class Fake:
        _async_get_json=AsyncMock(side_effect=[OfficeHoursHttpError(400),[]])
    assert await KretaApiClient.async_get_office_hours(Fake(),date(2027,1,1),date(2027,2,1))==[]
    assert Fake._async_get_json.await_count==2
    assert Fake._async_get_json.await_args_list[1].args==("Sajat/Fogadoorak",)
    assert not Fake._async_get_json.await_args_list[1].kwargs
    Fake._async_get_json=AsyncMock(side_effect=OfficeHoursHttpError(403))
    with pytest.raises(EAdminReadError) as err:
        await KretaApiClient.async_get_office_hours(Fake(), date(2027,1,1), date(2027,2,1))
    assert err.value.code=="403" and Fake._async_get_json.await_count==1

def test_message_preview_not_full_and_html_sanitized():
    body,clipped=plain_message_body("<p>Fixture <b>message</b></p><script>hidden</script>")
    assert "Fixture message" in body and "hidden" not in body and not clipped
    flat=[{"azonosito":1,"uzenetTargy":"Fixture","uzenetFeladoNev":"Sender fixture","isElolvasva":False}]
    data=normalize_messages(flat,inbox_only=True)
    assert data[0]["unread"] is True and not data[0].get("body_complete",False)

@pytest.mark.asyncio
async def test_inbox_never_fetches_unread_detail():
    flat=[
        {"azonosito":1,"uzenetTargy":"Unread fixture","uzenetFeladoNev":"Sender fixture","isElolvasva":False},
        {"azonosito":2,"uzenetTargy":"Read fixture","uzenetFeladoNev":"Sender fixture","isElolvasva":True},
    ]
    snippets=[
        {"azonosito":1,"tipus":{"kod":"BEERKEZETT"},"isElolvasva":False,"uzenet":{"targy":"Unread fixture","szoveg":"Preview fixture"}},
        {"azonosito":2,"tipus":{"kod":"BEERKEZETT"},"isElolvasva":True,"uzenet":{"targy":"Read fixture","szoveg":"Read preview"}},
    ]
    detail={"azonosito":2,"tipus":{"kod":"BEERKEZETT"},"isElolvasva":True,"uzenet":{"szoveg":"<p>Complete fixture</p>"}}
    class Fake:
        _async_get_eadmin_json=AsyncMock(side_effect=[flat,snippets,detail])
    data=await KretaApiClient.async_get_inbox(Fake())
    assert len(data)==2
    unread=next(x for x in data if x["unread"] is True)
    read=next(x for x in data if x["unread"] is False)
    assert not unread["body_complete"]
    assert read["body_complete"] and read["body"]=="Complete fixture"
    assert all(not any(k.startswith("_") for k in x) for x in data)
    assert [call.args for call in Fake._async_get_eadmin_json.await_args_list]==[("inbox",),("mailbox",),("message_detail","2")]
