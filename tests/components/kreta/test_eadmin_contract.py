"""Fixture coverage of EAdmin GET-only transport and defensive normalization."""
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp import ClientError
from custom_components.kreta.api.client import KretaApiClient
from custom_components.kreta.api import eadmin
from custom_components.kreta.api.exceptions import ApiResponseError, CannotConnectError, InvalidAuthError, KretaApiError


def _mail(ident, read, kind="BEERKEZETT"):
    return {"azonosito": ident, "tipus": {"kod": kind}, "isElolvasva": read,
            "uzenet": {"targy": "fixture", "szoveg": "fixture", "csatolmanyok": [{}]}}


def test_case_whitelist_and_closed_filter():
    rows = eadmin.normalize_cases([
        {"tipus": {"nev": "fixture"}, "statusz": {"rovidNev": "Open"},
         "ugyiratszam": "fixture-case", "bekuldesDatum": "2027-01-01",
         "utolsoModositasDatum": "2027-01-02", "private": "do-not-export"},
        {"tipusKod": "fixture", "statusz": "Waiting"},
        {"statusz": {"kod": "lezart"}},
        {"statusz": "Lezárt"},
        {"isLezart": True},
        {"statusz": None},
    ])
    assert len(rows) == 3 and rows[0]["type"] == "fixture"
    assert "private" not in repr(rows) and "do-not-export" not in repr(rows)
    assert rows[-1]["status"] == "(Ismeretlen állapot)"
    with pytest.raises(eadmin.EAdminReadError):
        eadmin.normalize_cases([{}])


@pytest.mark.parametrize("bad", [None, 0, False, [], "bad", "0", "9999999999999999999", "-1", "1/2"])
def test_mailbox_id_rejects_bad(bad):
    assert eadmin.mailbox_id(bad) is None


def test_schema_descriptions_no_private_values():
    assert eadmin.describe_inbox_schema(3) == "root_type=int"
    assert "other_fields=1" in eadmin.describe_inbox_schema({"secret-fixture": "fixture", "total": 1})
    result = eadmin.describe_inbox_schema([_mail(1, True), 2, {"unknown": "fixture"}])
    assert "nested_keys" in result and "fixture" not in result and "unknown" not in result
    with pytest.raises(eadmin.EAdminReadError):
        eadmin.normalize_messages([2], inbox_only=True)
    with pytest.raises(eadmin.EAdminReadError):
        eadmin.normalize_messages([{"uzenetTargy": "fixture"}], inbox_only=False)
    with pytest.raises(eadmin.EAdminReadError):
        eadmin.normalize_messages([{}], inbox_only=True)
    rows = eadmin.normalize_messages([_mail(1, True, "ELKULDOTT"), _mail(2, True)|{"isToroltElem": True},
                                     _mail(3, None), _mail(4, False)|{"uzenet": {"targy": None, "isVanCsatolmany": True}}],
                                    inbox_only=False, include_body=True)
    assert len(rows) == 2 and rows[0]["unread"] is None and rows[1]["has_attachments"] is True


def test_body_sanitization_limits_and_mismatch():
    text, clipped = eadmin.plain_message_body("<p>A<br/>B</p><table><tr><td>C</td></tr></table><embed src=x><span>Visible</span>")
    assert "A" in text and "Visible" in text and not clipped
    assert eadmin.plain_message_body(3) == (None, False)
    assert eadmin.plain_message_body("a" * 300000)[1] is True
    assert eadmin.normalize_message_detail(_mail(1, False), "1") == (None, False)
    assert eadmin.normalize_message_detail(_mail(1, True), "2") == (None, False)
    assert eadmin.normalize_message_detail(_mail(1, True, "ELKULDOTT"), "1") == (None, False)
    assert eadmin.normalize_message_detail(_mail(1, True), "1") == ("fixture", True)


@pytest.mark.parametrize("bad", [[1], [{"Tanar": {}, "Fogadoorak": [1]}], [{"Tanar": {}, "Fogadoorak": [{"Idopontok": [1]}]}]])
def test_office_invalid_shapes(bad):
    with pytest.raises(eadmin.EAdminReadError):
        eadmin.normalize_office_hours(bad)


def test_office_no_slots():
    row=eadmin.normalize_office_hours([{"Tanar": {}, "Fogadoorak": [{"IsJelentkezesFeatureEnabled": False}]}])[0]
    assert row["slots"] == [] and row["registration_enabled"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("error,code", [(ApiResponseError(),"schema"),(InvalidAuthError(),"auth"),
    (CannotConnectError(),"network"),(TimeoutError(),"network"),(KretaApiError(),"network"),
    (eadmin.EAdminReadError("schema"),"schema")])
async def test_office_error_classification(error,code):
    client=MagicMock()
    client._async_get_json=AsyncMock(side_effect=error)
    with pytest.raises(eadmin.EAdminReadError) as err:
        await KretaApiClient.async_get_office_hours(client,date(2027,1,1),date(2027,2,1))
    assert err.value.code == code


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [eadmin.EAdminReadError("404"), [{"unknown": "fixture"}]])
async def test_inbox_fallback(first):
    client=MagicMock()
    client._async_get_eadmin_json=AsyncMock(side_effect=[first, [_mail(1, False)]])
    assert len(await KretaApiClient.async_get_inbox(client))==1
    assert [c.args for c in client._async_get_eadmin_json.await_args_list]==[("inbox",),("mailbox",)]


@pytest.mark.asyncio
@pytest.mark.parametrize("responses,code", [([eadmin.EAdminReadError("403")],"403"),
    ([eadmin.EAdminReadError("404"),[{}]],"schema")])
async def test_inbox_fallback_failure(responses,code):
    client=MagicMock()
    client._async_get_eadmin_json=AsyncMock(side_effect=responses)
    with pytest.raises(eadmin.EAdminReadError) as err:
        await KretaApiClient.async_get_inbox(client)
    assert err.value.code==code


@pytest.mark.asyncio
async def test_inbox_duplicates_and_newer_unread():
    client=MagicMock()
    flat=[{"azonosito": n,"uzenetTargy":"fixture","isElolvasva":True} for n in (1,1,2,3)]
    client._async_get_eadmin_json=AsyncMock(side_effect=[flat,[_mail(1,True),_mail(2,False),_mail(3,True),_mail(3,True),_mail("bad",True)],eadmin.EAdminReadError("404")])
    rows=await KretaApiClient.async_get_inbox(client)
    assert len(rows)==4 and not any(r["body_complete"] for r in rows)
    assert all(c.args[1] not in ("1","2") for c in client._async_get_eadmin_json.await_args_list if c.args[0]=="message_detail")


@pytest.mark.asyncio
async def test_inbox_preview_failure_preserves_metadata():
    client=MagicMock()
    client._async_get_eadmin_json=AsyncMock(side_effect=[[{"azonosito":1,"uzenetTargy":"fixture","isElolvasva":False}],TimeoutError()])
    rows=await KretaApiClient.async_get_inbox(client)
    assert len(rows)==1 and rows[0]["body"] is None


def _response(status, payload=None, error=None):
    response=MagicMock(status=status)
    response.json=AsyncMock(side_effect=error, return_value=payload)
    context=MagicMock()
    context.__aenter__=AsyncMock(return_value=response)
    context.__aexit__=AsyncMock(return_value=False)
    return context


def _client(**kwargs):
    client=MagicMock()
    client.async_authenticate=AsyncMock()
    client.async_reauthenticate=AsyncMock()
    client._access_token="fictional-access-token"
    client._session.get=MagicMock(**kwargs)
    return client


@pytest.mark.asyncio
async def test_transport_read_only_fixed_routes_and_auth_refresh():
    client=_client(side_effect=[_response(401),_response(200,[]),_response(200,[])])
    assert await KretaApiClient._async_get_eadmin_json(client,"cases")==[]
    assert await KretaApiClient._async_get_eadmin_json(client,"message_detail","12")==[]
    client.async_reauthenticate.assert_awaited_once()
    calls=client._session.get.call_args_list
    assert calls[0].args[0].endswith("/ugy/kerelmek")
    assert calls[0].kwargs["params"]=={"isLezartakIs":"false"}
    assert calls[-1].args[0].endswith("/kommunikacio/postaladaelemek/12")
    assert all(c.kwargs["allow_redirects"] is False for c in calls)
    assert not client._session.post.called


@pytest.mark.asyncio
@pytest.mark.parametrize("resource,ident,response,code", [
    ("message_detail","bad",None,"schema"), ("message_detail","12",_response(401),"401"),
    ("inbox",None,_response(403),"403"), ("mailbox",None,_response(200,error=ValueError()),"schema")])
async def test_transport_status_handling(resource,ident,response,code):
    client=_client(return_value=response)
    with pytest.raises(eadmin.EAdminReadError) as err:
        await KretaApiClient._async_get_eadmin_json(client,resource,ident)
    assert err.value.code==code
    client.async_reauthenticate.assert_not_awaited()


@pytest.mark.asyncio
async def test_transport_connection_and_missing_auth():
    client=_client(side_effect=ClientError())
    with pytest.raises(eadmin.EAdminReadError) as err:
        await KretaApiClient._async_get_eadmin_json(client,"inbox")
    assert err.value.code=="network"
    client._access_token=None
    with pytest.raises(eadmin.EAdminReadError) as err:
        await KretaApiClient._async_get_eadmin_json(client,"inbox")
    assert err.value.code=="auth"


@pytest.mark.asyncio
async def test_cases_client():
    client=MagicMock()
    client._async_get_eadmin_json=AsyncMock(return_value=[])
    assert await KretaApiClient.async_get_ongoing_cases(client)==[]
    client._async_get_eadmin_json.assert_awaited_once_with("cases")
