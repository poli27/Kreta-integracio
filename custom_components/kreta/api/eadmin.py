"""Read-only, minimal e-Administration payload normalization."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any


class EAdminReadError(Exception):
    """Fixed, non-sensitive failure code for optional e-Administration."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def error_label(code: str) -> str:
    """Safe UI-facing message without any raw KRÉTA response data."""
    return {
        "401": "A KRÉTA hitelesítés sikertelen.",
        "403": "Nincs jogosultság az adatok lekérésére.",
        "404": "A KRÉTA adatvégpontja nem érhető el.",
        "network": "A KRÉTA átmenetileg nem érhető el.",
        "schema": "A KRÉTA válasza nem a várt formátumú.",
        "auth": "A KRÉTA hitelesítés sikertelen.",
    }.get(code, "A KRÉTA-adatok lekérése sikertelen.")


def _mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _text(value: Any, limit: int = 500) -> str | None:
    if isinstance(value, str):
        result = " ".join(value.split()).strip()
        return result[:limit] or None
    return None


def _label(value: Any) -> str | None:
    if isinstance(value, str):
        return _text(value)
    item = _mapping(value)
    return _text(item.get("nev")) or _text(item.get("rovidNev"))


def _entries(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, list) or any(not isinstance(item, dict) for item in payload):
        raise EAdminReadError("schema")
    return payload



_BODY_MAX = 65_536
_RAW_BODY_MAX = 262_144
_MAILBOX_ID = re.compile(r"[1-9][0-9]{0,18}\Z")


def mailbox_id(value: Any) -> str | None:
    """Canonical validated mailbox item id, only used in the existing server API."""
    if type(value) is int:
        value = str(value)
    if not isinstance(value, str) or not _MAILBOX_ID.fullmatch(value):
        return None
    return value if int(value) <= 9_223_372_036_854_775_807 else None


class _BodyTextParser(HTMLParser):
    """Render only visible message text, never HTML or external assets."""

    _BLOCKS = {"br", "p", "div", "li", "ul", "ol", "tr", "h1", "h2", "h3", "h4", "pre", "blockquote", "hr", "section", "article"}
    _IGNORED = {"script", "style", "head", "iframe", "object", "embed", "svg", "math", "template", "noscript"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "embed":
            return
        if tag in self._IGNORED:
            self.ignored.append(tag)
        elif not self.ignored:
            if tag in self._BLOCKS:
                self.parts.append("\n")
            elif tag in {"td", "th"}:
                self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag in self._BLOCKS:
            self.parts.append("\n")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._BLOCKS and not self.ignored:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.ignored:
            self.parts.append(data)


def plain_message_body(value: Any) -> tuple[str | None, bool]:
    """Return sanitized plain text and whether a defensive length limit was hit."""
    if not isinstance(value, str):
        return None, False
    clipped = len(value) > _RAW_BODY_MAX
    raw = value[:_RAW_BODY_MAX]
    parser = _BodyTextParser()
    try:
        parser.feed(raw)
        parser.close()
    except (AssertionError, ValueError):
        return None, False
    text = "".join(parser.parts).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    text = "\n".join(re.sub(r"[^\S\n]+", " ", line).strip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) > _BODY_MAX:
        clipped = True
        text = text[:_BODY_MAX]
    return text, clipped


def normalize_message_detail(payload: Any, requested_id: str) -> tuple[str | None, bool]:
    """Accept full text only for the exact, still-read, incoming mailbox item."""
    if (
        not isinstance(payload, dict)
        or mailbox_id(payload.get("azonosito")) != requested_id
        or payload.get("isElolvasva") is not True
        or payload.get("isToroltElem") is True
        or _mapping(payload.get("tipus")).get("kod") != "BEERKEZETT"
    ):
        return None, False
    body, clipped = plain_message_body(_mapping(payload.get("uzenet")).get("szoveg"))
    return body, body is not None and not clipped


def normalize_messages(payload: Any, *, inbox_only: bool, include_body: bool = False) -> list[dict[str, Any]]:
    """Whitelist the inbox list; do not request detail views or mark anything read."""
    result = []
    for item in _entries(payload):
        kind = _text(_mapping(item.get("tipus")).get("kod"))
        if item.get("isToroltElem") is True or (kind and kind != "BEERKEZETT"):
            continue
        if not kind and not inbox_only:
            raise EAdminReadError("schema")
        # The inbox-only endpoint uses a flat list of mailbox metadata;
        # the general mailbox endpoint uses nested uzenet objects.
        message = item.get("uzenet")
        read = item.get("isElolvasva")
        if isinstance(message, dict) and any(key in message for key in ("targy", "feladoNev", "kuldesDatum")):
            subject, sender, sent_at = (
                message.get("targy"), message.get("feladoNev"), message.get("kuldesDatum")
            )
            attachments = message.get("csatolmanyok")
            attachment_flag = bool(attachments) if isinstance(attachments, list) else message.get("isVanCsatolmany")
        elif any(key in item for key in ("uzenetTargy", "uzenetFeladoNev", "uzenetKuldesDatum")):
            subject, sender, sent_at = (
                item.get("uzenetTargy"), item.get("uzenetFeladoNev"), item.get("uzenetKuldesDatum")
            )
            attachment_flag = item.get("hasCsatolmany")
        else:
            raise EAdminReadError("schema")
        normalized = {
            "subject": _text(subject) or "(Nincs tárgy)",
            "sender": _text(sender),
            "sent_at": _text(sent_at, 80),
            "unread": not read if isinstance(read, bool) else None,
            "has_attachments": attachment_flag if isinstance(attachment_flag, bool) else None,
        }
        if include_body:
            body, _ = plain_message_body(_mapping(message).get("szoveg"))
            normalized.update({
                "_mailbox_id": mailbox_id(item.get("azonosito")),
                "body": body,
                # The KRÉTA list endpoint has historically capped body text.
                # Only a validated detail response can establish completeness.
                "body_complete": False,
            })
        result.append(normalized)
    result.sort(key=lambda item: item["sent_at"] or "", reverse=True)
    return result


def normalize_cases(payload: Any) -> list[dict[str, Any]]:
    """Only case type, status, reference, submission and modification timestamps."""
    result = []
    for item in _entries(payload):
        state = item.get("statusz")
        state_code = _text(_mapping(state).get("kod"))
        status = _label(state)
        if item.get("isLezart") is True or (state_code and state_code.casefold() == "lezart") or (status and status.casefold() == "lezárt"):
            continue
        if not any(key in item for key in ("statusz", "tipus", "tipusKod", "ugyiratszam", "bekuldesDatum")):
            raise EAdminReadError("schema")
        result.append({
            "type": _label(item.get("tipus")) or _text(item.get("tipusKod")) or "(Ismeretlen ügytípus)",
            "status": status or "(Ismeretlen állapot)",
            "case_number": _text(item.get("ugyiratszam"), 120),
            "submitted_at": _text(item.get("bekuldesDatum"), 80),
            "updated_at": _text(item.get("utolsoModositasDatum"), 80),
        })
    result.sort(key=lambda item: item["updated_at"] or item["submitted_at"] or "", reverse=True)
    return result


def describe_inbox_schema(value: Any) -> str:
    """Describe types and recognized keys only; never values or unknown keys."""
    fields = {
        "azonosito", "uzenetAzonosito", "tipus", "isToroltElem", "isElolvasva",
        "uzenet", "uzenetTargy", "uzenetFeladoNev", "uzenetKuldesDatum",
        "hasCsatolmany", "items", "data", "total", "count", "rows", "result",
    }
    message_fields = {"targy", "feladoNev", "kuldesDatum", "csatolmanyok", "isVanCsatolmany"}
    if isinstance(value, dict):
        present = {key: type(value[key]).__name__ for key in sorted(fields & value.keys())}
        return f"dict fields={present} other_fields={len(value) - len(present)}"
    if not isinstance(value, list):
        return f"root_type={type(value).__name__}"
    row_types = sorted({type(row).__name__ for row in value})
    present: dict[str, set[str]] = {}
    nested: dict[str, set[str]] = {}
    for row in value[:30]:
        if not isinstance(row, dict):
            continue
        for key in fields & row.keys():
            present.setdefault(key, set()).add(type(row[key]).__name__)
        msg = row.get("uzenet")
        if isinstance(msg, dict):
            for key in message_fields & msg.keys():
                nested.setdefault(key, set()).add(type(msg[key]).__name__)
    row_info = {key: sorted(types) for key, types in sorted(present.items())}
    nested_info = {key: sorted(types) for key, types in sorted(nested.items())}
    return f"list count={len(value)} row_types={row_types} keys={row_info} nested_keys={nested_info}"


def normalize_office_hours(payload: Any) -> list[dict[str, Any]]:
    """Read-only teacher-grouped office hours, excluding all internal IDs."""
    if not isinstance(payload, list):
        raise EAdminReadError("schema")
    items = []
    for group in payload:
        if not isinstance(group, dict) or not isinstance(group.get("Tanar"), dict) or not isinstance(group.get("Fogadoorak"), list):
            raise EAdminReadError("schema")
        teacher = _text(group["Tanar"].get("Nev"))
        for item in group["Fogadoorak"]:
            if not isinstance(item, dict):
                raise EAdminReadError("schema")
            slots = item.get("Idopontok")
            if slots is None:
                slots = []
            if not isinstance(slots, list) or any(not isinstance(slot, dict) for slot in slots):
                raise EAdminReadError("schema")
            flag = item.get("IsJelentkezesFeatureEnabled")
            items.append({"teacher": teacher, "room": _text(_mapping(item.get("Terem")).get("Nev")),
                "start": _text(item.get("KezdoIdopont"), 80), "end": _text(item.get("VegIdopont"), 80),
                "registration_deadline": _text(item.get("JelentkezesHatarido"), 80),
                "registration_enabled": flag if isinstance(flag, bool) else None,
                "slots": [{"start": _text(slot.get("KezdoIdopont"), 80), "end": _text(slot.get("VegIdopont"), 80),
                           "registered": slot.get("IsJelentkeztem") if isinstance(slot.get("IsJelentkeztem"), bool) else None} for slot in slots]})
    return sorted(items, key=lambda x: (x["start"] or "", x["teacher"] or ""))
