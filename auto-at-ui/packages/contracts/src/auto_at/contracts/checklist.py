"""Versioned contracts for uploaded QA checklists (shared by control plane and dashboard client).

Columns are addressed by a 0-based index into the sheet's `header` list, which the upload preview
returns, so a client never converts spreadsheet column letters. Only the five text columns
(`page`, `area`, `item`, `content`, `label`) may reach a model; the two result columns hold the
original verdict text of the sheet and are replaced on export.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Viewport = Literal["desktop", "mobile"]


class ColumnRole(StrEnum):
    PAGE = "page"
    AREA = "area"
    ITEM = "item"
    CONTENT = "content"
    LABEL = "label"
    RESULT_DESKTOP = "result_desktop"
    RESULT_MOBILE = "result_mobile"


# Roles a checklist cannot be read without: what to check, and where each viewport's verdict goes.
REQUIRED_ROLES = (
    ColumnRole.ITEM,
    ColumnRole.CONTENT,
    ColumnRole.RESULT_DESKTOP,
    ColumnRole.RESULT_MOBILE,
)
# Roles whose empty cells inherit the value of a merged range (a vertical merge shows its value
# once, on the first row).
MERGE_FILL_ROLES = (ColumnRole.PAGE, ColumnRole.AREA, ColumnRole.ITEM, ColumnRole.CONTENT)


class ColumnMap(BaseModel):
    """Which sheet column plays which role; `header_row` is the 1-based row holding the headings."""

    model_config = ConfigDict(extra="forbid")

    header_row: int = Field(ge=1, le=1_048_576)
    page: int | None = Field(default=None, ge=0, le=16_383)
    area: int | None = Field(default=None, ge=0, le=16_383)
    item: int = Field(ge=0, le=16_383)
    content: int = Field(ge=0, le=16_383)
    label: int | None = Field(default=None, ge=0, le=16_383)
    result_desktop: int = Field(ge=0, le=16_383)
    result_mobile: int = Field(ge=0, le=16_383)

    @model_validator(mode="after")
    def columns_are_distinct(self) -> ColumnMap:
        columns = self.columns()
        if len(set(columns.values())) != len(columns):
            raise ValueError("each role needs its own column")
        return self

    def columns(self) -> dict[ColumnRole, int]:
        """Roles that were mapped, in a stable order."""
        found = {role: getattr(self, role.value) for role in ColumnRole}
        return {role: index for role, index in found.items() if index is not None}


class ChecklistRow(BaseModel):
    """One check row, with merged cells already resolved and `row_no` the sheet's own row number."""

    model_config = ConfigDict(extra="forbid")

    row_no: int = Field(ge=1)
    page: str = ""
    area: str = ""
    item: str = ""
    content: str = ""
    label: str = ""
    orig_desktop: str = ""
    orig_mobile: str = ""


class ChecklistState(StrEnum):
    PARSED = "parsed"
    ANALYZING = "analyzing"
    ANALYZED = "analyzed"
    RESOLVED = "resolved"
    APPROVED = "approved"
    RUNNING = "running"
    DONE = "done"


class ResultStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    ERROR = "error"
    NA = "na"
    MANUAL = "manual"
    NOT_RUN = "not_run"
    AGENT_ADVISORY = "agent_advisory"
