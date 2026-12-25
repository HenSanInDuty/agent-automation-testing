"""The page map of a checklist: what one read-only scan of the target page found.

Plan checklist-scan-first. Pure functions and models, no I/O. A scan lists, per viewport, the
named elements of the page (with whether the Playwright locator that finds each matches exactly
one) and the API requests the page made. `merge_viewports` joins the two viewports into one
`PageMap`; `expand` turns the element codes the model chose into `TargetRef`s built from the
map, so a code the map does not know can never become a target; `mapped_resolve` writes the
"found" document of a row from the map, with the same shape a find-the-elements run writes.

Of a JSON reply only the names of its fields are ever kept, never a value (`safe_field_names`).
"""

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from agents.shared.redaction import redact_value
from auto_at.contracts.checklist_analysis import (
    ELEMENT_PATTERN,
    PAGE_LEVEL_KINDS,
    RowPlan,
    TargetRef,
    Within,
)
from pydantic import BaseModel, ConfigDict, Field, model_validator

from application.checklist_checks_dynamic import REQUEST_LIMIT
from application.checklist_renderer import CHECK_RENDERERS

MAP_VERSION = 1
MAX_ELEMENTS = 200
MAX_REQUESTS = 40
MAX_FIELDS = 60
MAX_FIELD_DEPTH = 5
FIELD_NAME_CHARS = 40
FIELD_PATH_CHARS = 120
ViewName = Literal["desktop", "mobile"]
_SIZES: dict[str, tuple[int, int]] = {"desktop": (1280, 720), "mobile": (390, 844)}
# Not taken from `checklist_export`: that module reaches `checklist_page`, which reads this map.
VIEWPORTS = tuple(_SIZES)

_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_LONG_NUMBER = re.compile(r"\d{5,}")
_LONG_HEX = re.compile(r"[0-9a-fA-F]{16,}")
_BASE64ISH = re.compile(r"[A-Za-z0-9+/_-]{20,}={0,2}")
_FIELD_NAME = re.compile(r"[A-Za-z0-9_$-]+")


# -- the stored map ------------------------------------------------------------------------------


class _Closed(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ViewportInfo(_Closed):
    w: int = Field(ge=1)
    h: int = Field(ge=1)
    scanned: bool
    count: int = Field(ge=0)
    title: str = Field(default="", max_length=200)
    unnamed: int = Field(default=0, ge=0)


class Crop(_Closed):
    artifact_id: str = Field(min_length=1, max_length=64)


class Facts(_Closed):
    """What was seen at rest, shown as a preview only; never a verdict."""

    cursor: str | None = Field(default=None, max_length=40)
    target: str | None = Field(default=None, max_length=40)
    href_host: str | None = Field(default=None, max_length=200)
    href_path: str | None = Field(default=None, max_length=200)


class MapElement(_Closed):
    kind: Literal["role", "text", "alt", "label"]  # how the locator finds it
    role: str | None = Field(default=None, max_length=40)
    name: str = Field(min_length=1, max_length=200)  # accessible name, text, alt or label
    text: str | None = Field(default=None, max_length=200)
    tag: str | None = Field(default=None, max_length=40)
    region: Within  # the part of the page it sits in
    within: Within | None  # the part the locator needs to name to match one element
    visible: dict[ViewName, bool]
    unique: dict[ViewName, bool]
    locator_ok: bool
    box: dict[ViewName, list[int]] = Field(default_factory=dict)
    crop: dict[ViewName, Crop | None] = Field(default_factory=dict)
    facts: Facts = Field(default_factory=Facts)

    @model_validator(mode="after")
    def role_kind_has_a_role(self) -> "MapElement":
        if self.kind == "role" and not self.role:
            raise ValueError("a role element needs its role")
        return self


class MapRequest(_Closed):
    id: str = Field(pattern=r"^r\d{1,3}$")
    method: str = Field(max_length=10)
    path: str = Field(max_length=200)
    status: int | None = None
    content_type: str | None = Field(default=None, max_length=100)
    kind: Literal["xhr", "fetch"]
    screens: list[ViewName]
    fields: list[str] = Field(default_factory=list, max_length=MAX_FIELDS)
    body_read: bool = False  # False: the page never read this reply, so its fields are unknown


class PageMap(_Closed):
    version: Literal[1] = MAP_VERSION
    run_id: str = Field(min_length=1, max_length=64)
    scanned_at: datetime
    request_id: str | None = Field(default=None, max_length=64)
    truncated: bool = False
    viewports: dict[ViewName, ViewportInfo]
    elements: dict[str, MapElement] = Field(max_length=MAX_ELEMENTS)
    requests: list[MapRequest] = Field(default_factory=list, max_length=MAX_REQUESTS)

    @model_validator(mode="after")
    def codes_are_element_codes(self) -> "PageMap":
        if any(re.fullmatch(ELEMENT_PATTERN, code) is None for code in self.elements):
            raise ValueError("an element key is not an element code")
        return self


# -- codes, paths, field names -------------------------------------------------------------------


def element_id(kind: str, name: str, region: str, ordinal: int) -> str:
    """`e_` and 8 hex digits of sha256 over (kind, name, region, ordinal among equal ones).

    `kind` is the role of a role-found element, else `text`, `alt` or `label`. The same element
    gets the same code on every scan, so a row a person kept can still be found after a re-plan.
    """
    key = "\x1f".join((kind, unicodedata.normalize("NFC", name), region, str(ordinal)))
    return "e_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:8]


def _id_like(text: str) -> bool:
    """Looks like data (a number, a uuid, a long hex or base64 string), not a name."""
    if text.isdigit() or _UUID.fullmatch(text) or _LONG_HEX.fullmatch(text):
        return True
    return bool(
        _BASE64ISH.fullmatch(text)
        and any(char.isdigit() for char in text)
        and any(char.isupper() for char in text)
        and any(char.islower() for char in text)
    )


def normalise_path(url: str) -> str:
    """The path of `url` with no query or fragment, id-like segments replaced by `:id`."""
    try:
        path = urlsplit(url).path
    except ValueError:
        return "/"
    parts = [
        ":id" if part and (_UUID.fullmatch(part) or _LONG_NUMBER.fullmatch(part)
                           or _LONG_HEX.fullmatch(part)) else part
        for part in path.split("/")
    ]
    return ("/".join(parts) or "/")[:200]


def safe_field_names(names: Iterable[object]) -> list[str]:
    """Field paths ("data.shop.items[].title") that are plain names; at most 60.

    A path is kept when it is at most 5 levels deep and 120 characters long, and every level is
    at most 40 characters of `[A-Za-z0-9_$-]` (a trailing `[]` marks an array) and does not look
    like data. A name that is a value in disguise (all digits, uuid, long hex, long base64-like)
    is dropped. Only names are ever returned.
    """
    kept: list[str] = []
    for name in names:
        if not isinstance(name, str) or not 0 < len(name) <= FIELD_PATH_CHARS or name in kept:
            continue
        levels = name.split(".")
        if len(levels) > MAX_FIELD_DEPTH:
            continue
        bare = [level.removesuffix("[]") for level in levels]
        if all(
            0 < len(level) <= FIELD_NAME_CHARS
            and _FIELD_NAME.fullmatch(level)
            and not _id_like(level)
            for level in bare
        ):
            kept.append(name)
        if len(kept) == MAX_FIELDS:
            break
    return kept


def _host(href: object) -> str | None:
    try:
        host = urlsplit(href).hostname if isinstance(href, str) else None
    except ValueError:
        return None
    return host[:200] if host else None


def _sanitise_facts(facts: object) -> dict[str, object]:
    facts = facts if isinstance(facts, Mapping) else {}
    href = facts.get("href")
    host = _host(href) if isinstance(href, str) else facts.get("href_host")
    path = normalise_path(href) if isinstance(href, str) else facts.get("href_path")
    out: dict[str, object] = {"cursor": facts.get("cursor"), "target": facts.get("target")}
    out["href_host"] = redact_value(host) if isinstance(host, str) else None
    out["href_path"] = (
        redact_value(normalise_path(path)) if isinstance(path, str) and path else None
    )
    return {
        key: value[:40 if key in {"cursor", "target"} else 200] if isinstance(value, str) else None
        for key, value in out.items()
    }


def sanitise_scan(raw: Mapping[str, Any]) -> dict[str, Any]:
    """One viewport's raw scan data with everything that could carry a value removed.

    Keeps a fixed set of keys only. Request addresses lose query, fragment and ids; field names
    are filtered by `safe_field_names`; a link's address is cut to host and path; `redact_value`
    runs over every text that is not an element's own name (a name is what a locator needs,
    verbatim, and is text the page shows anyway).
    """
    elements = []
    for item in raw.get("elements") or []:
        if not isinstance(item, Mapping):
            continue
        elements.append({
            **{key: item.get(key) for key in (
                "kind", "role", "name", "text", "tag", "region", "within", "visible", "unique",
                "box", "crop")},
            "text": str(item["text"])[:200] if item.get("text") else None,
            "tag": str(item["tag"])[:40] if item.get("tag") else None,
            "role": str(item["role"])[:40] if item.get("role") else None,
            "facts": _sanitise_facts(item.get("facts")),
        })
    requests = []
    for item in raw.get("requests") or []:
        if not isinstance(item, Mapping):
            continue
        address = item.get("path") or item.get("url") or ""
        content_type = item.get("content_type")
        requests.append({
            "method": str(item.get("method") or "GET").upper()[:10],
            "path": redact_value(normalise_path(str(address))),
            "status": item.get("status") if type(item.get("status")) is int else None,
            "content_type": redact_value(content_type)[:100]
            if isinstance(content_type, str) else None,
            "kind": item.get("kind"),
            "fields": safe_field_names(item.get("fields") or []),
            "body_read": item.get("body_read") is True,
        })
    title = raw.get("title")
    return {
        "scanned": raw.get("scanned", True) is not False,
        "w": raw.get("w"), "h": raw.get("h"),
        "title": redact_value(title)[:200] if isinstance(title, str) else "",
        "truncated": raw.get("truncated") is True,
        "elements": elements, "requests": requests,
    }


# -- merging the two viewports -------------------------------------------------------------------


def _coded(raw: Mapping[str, Any]) -> tuple[dict[str, dict[str, Any]], int]:
    """`{code: element}` of one viewport, and how many elements had no name (no code)."""
    seen: dict[tuple[str, str, str], int] = {}
    coded: dict[str, dict[str, Any]] = {}
    unnamed = 0
    for item in raw.get("elements") or []:
        name = str(item.get("name") or "").strip()
        if not name:
            unnamed += 1
            continue
        kind = item.get("kind") or "role"
        role = item.get("role") if kind == "role" else None
        region = item.get("region") or "outside"
        key = (str(role or kind), name, region)
        ordinal = seen[key] = seen.get(key, -1) + 1
        coded[element_id(key[0], name, region, ordinal)] = {
            **item, "kind": kind, "role": role, "name": name[:200], "region": region}
    return coded, unnamed


def _merge_element(views: dict[str, dict[str, Any]]) -> dict[str, Any]:
    first = next(iter(views.values()))
    narrowing = {
        (item.get("within") or None)
        for item in views.values() if item.get("unique") is True
    }
    # One locator serves both viewports: it needs the same `within` wherever it is unique.
    locator_ok = len(narrowing) == 1
    return {
        "kind": first["kind"], "role": first["role"], "name": first["name"],
        "text": first.get("text"), "tag": first.get("tag"), "region": first["region"],
        "within": next(iter(narrowing)) if locator_ok else None,
        "visible": {view: views.get(view, {}).get("visible") is True for view in VIEWPORTS},
        "unique": {view: views.get(view, {}).get("unique") is True for view in VIEWPORTS},
        "locator_ok": locator_ok,
        "box": {
            view: [int(value) for value in item["box"]]
            for view, item in views.items()
            if isinstance(item.get("box"), list) and len(item["box"]) == 4
        },
        "crop": {
            view: {"artifact_id": str(views[view]["crop"])}
            if views.get(view, {}).get("crop") else None
            for view in VIEWPORTS
        },
        "facts": first.get("facts") or {},
    }


def merge_viewports(
    desktop: Mapping[str, Any] | None, mobile: Mapping[str, Any] | None, *,
    run_id: str, scanned_at: datetime, request_id: str | None = None,
) -> PageMap:
    """Join the sanitised raw scans (`sanitise_scan`) of the two viewports into one `PageMap`.

    An element is the same in both when kind, name, region and its rank among equals match. An
    element seen at one viewport only is kept (the other is `unique: false`). Past 200 elements
    or 40 requests the rest is dropped and `truncated` is set. A viewport that is None or
    `scanned: false` is recorded as not scanned.
    """
    raws: dict[str, Mapping[str, Any] | None] = {"desktop": desktop, "mobile": mobile}
    coded: dict[str, dict[str, dict[str, Any]]] = {}
    viewports: dict[str, dict[str, Any]] = {}
    truncated = False
    for view, raw in raws.items():
        scanned = raw is not None and raw.get("scanned", True) is not False
        elements, unnamed = _coded(raw) if scanned and raw is not None else ({}, 0)
        coded[view] = elements
        width, height = _SIZES[view]
        viewports[view] = {
            "w": (raw or {}).get("w") or width, "h": (raw or {}).get("h") or height,
            "scanned": scanned, "count": len(elements),
            "title": (raw or {}).get("title") or "", "unnamed": unnamed,
        }
        truncated = truncated or (scanned and (raw or {}).get("truncated") is True)
    codes = list(dict.fromkeys(code for view in VIEWPORTS for code in coded[view]))
    if len(codes) > MAX_ELEMENTS:
        codes, truncated = codes[:MAX_ELEMENTS], True
    elements = {
        code: _merge_element({view: coded[view][code] for view in VIEWPORTS if code in coded[view]})
        for code in codes
    }
    requests: dict[tuple[str, str], dict[str, Any]] = {}
    for view, raw in raws.items():
        if not viewports[view]["scanned"] or raw is None:
            continue
        for item in raw.get("requests") or []:
            if item.get("kind") not in {"xhr", "fetch"}:
                continue
            merged = requests.setdefault(
                (item["method"], item["path"]),
                {**item, "screens": [], "fields": [], "body_read": False})
            if view not in merged["screens"]:
                merged["screens"].append(view)
            merged["fields"] = safe_field_names([*merged["fields"], *item["fields"]])
            merged["body_read"] = merged["body_read"] or item["body_read"] is True
    listed = list(requests.values())
    if len(listed) > MAX_REQUESTS:
        listed, truncated = listed[:MAX_REQUESTS], True
    return PageMap(
        run_id=run_id, scanned_at=scanned_at, request_id=request_id, truncated=truncated,
        viewports=viewports, elements=elements,
        requests=[{**item, "id": f"r{number}"} for number, item in enumerate(listed, start=1)],
    )


# -- the codes the model chose -------------------------------------------------------------------


def target_of(element: MapElement) -> TargetRef:
    """The `TargetRef` that finds `element` the way the scan counted it (never carries `code`)."""
    narrow = {"within": element.within}
    if element.kind == "role":
        return TargetRef(role=element.role, name=element.name, **narrow)
    return TargetRef(**{element.kind: element.name}, **narrow)


def _expanded(target: TargetRef | None, page_map: PageMap | None) -> TargetRef | None:
    if target is None or target.element is None:
        return target
    element = page_map.elements.get(target.element) if page_map is not None else None
    if element is None or not element.locator_ok:
        return TargetRef()  # an unknown code is no target: `plan_problem` says `target_missing`
    return target_of(element).model_copy(update={"element": target.element})


def expand(plan: RowPlan, page_map: PageMap | None) -> RowPlan:
    """`plan` with every target that carries an element code rebuilt from `page_map`.

    The code is kept in `element`; every other field the model or a person sent is dropped. A
    code the map does not know, or whose locator does not match one element, becomes an empty
    target. A target with no code is left as it is. Never makes a `literal_id`.
    """
    if plan.row_class != "check":
        return plan
    update: dict[str, object] = {}
    if plan.target is not None:
        update["target"] = _expanded(plan.target, page_map)
    if plan.targets is not None:
        update["targets"] = [_expanded(target, page_map) for target in plan.targets]
    return plan.model_copy(update=update)


# -- the "found" document of a row ---------------------------------------------------------------


def _same_target(stored: TargetRef, made: TargetRef) -> bool:
    return stored.model_copy(update={"element": None}) == made


def _match(code: str, element: MapElement, view: str, run_id: str) -> dict[str, object]:
    crop = element.crop.get(view)
    return {
        "count": 1, "tag": element.tag or element.role or element.kind, "name": element.name[:120],
        "html_excerpt": "", "source": "scan", "element": code,
        # The dashboard builds the picture's address from the run that scanned it and the artifact.
        "crop": {"run_id": run_id, **crop.model_dump()} if crop is not None else None,
        "facts": element.facts.model_dump(),
    }


def _element_entry(
    plan: RowPlan, page_map: PageMap, view: str
) -> dict[str, object] | None:
    targets = plan.targets or [plan.target]
    parts: list[dict[str, object]] = []
    for target in targets:
        element = page_map.elements.get(target.element or "") if target else None
        if (
            target is None or element is None or not element.locator_ok
            or element.unique.get(view) is not True
            or not _same_target(target, target_of(element))
        ):
            return None
        parts.append(_match(target.element or "", element, view, page_map.run_id))
    return {**parts[0], "parts": parts} if plan.targets else parts[0]


def _matches(pattern: str, path: str) -> bool:
    """A request address against `url_pattern`: a glob (`*`, `**`) or, without one, a fragment."""
    pattern = re.sub(r"^https?://[^/]+", "", pattern)
    if "*" not in pattern:
        return pattern in path
    body = ".*".join(re.escape(part) for part in re.split(r"\*+", pattern))
    return re.fullmatch(body if pattern.startswith("/") else f".*{body}", path) is not None


def mapped_resolve(
    plan: RowPlan, page_map: PageMap | None, viewports: Sequence[str] = VIEWPORTS
) -> dict[str, object] | None:
    """The `resolve` document of a check row, or None when the map cannot say it is found.

    A viewport is filled only when the scan read it. Rows with a target need every target to be a
    known, unique element at that viewport, stored exactly as the map would build it (`element`
    aside). Page-level rows are found at a scanned viewport (`count: 1`, the page's title).
    `network_state` is found when a request of the map matches `url_pattern`. Anything else
    (a row without a renderer yet, `attribute_literal`, a hand-described target) is None. A
    viewport the kind does not run on is `not_applicable`, as in `row_resolve`.
    """
    kind = plan.check_kind or ""
    renderer = CHECK_RENDERERS.get(kind)
    if (
        page_map is None or plan.row_class != "check" or kind == "attribute_literal"
        or (renderer is None and kind not in PAGE_LEVEL_KINDS)
    ):
        return None
    document: dict[str, object] = {}
    for view in viewports:
        if renderer is not None and renderer.desktop_only and view == "mobile":
            document[view] = {"count": None, "reason": "not_applicable"}
            continue
        info = page_map.viewports.get(view)
        if info is None or not info.scanned:
            return None
        if kind == "network_state":
            pattern = plan.params.get("url_pattern")
            hits = [
                item.path for item in page_map.requests
                if isinstance(pattern, str) and pattern and _matches(pattern, item.path)
            ]
            if not hits:
                return None
            entry: dict[str, object] = {
                "count": 1, "tag": "network", "name": f"{len(hits)} request(s)",
                "html_excerpt": "\n".join(hits)[:300], "requests": hits[:REQUEST_LIMIT],
                "source": "scan",
            }
        elif kind in PAGE_LEVEL_KINDS:
            entry = {
                "count": 1, "tag": "page", "name": info.title[:120], "html_excerpt": "",
                "source": "scan",
            }
        else:
            found = _element_entry(plan, page_map, view)
            if found is None:
                return None
            entry = found
        document[view] = entry
    return document
