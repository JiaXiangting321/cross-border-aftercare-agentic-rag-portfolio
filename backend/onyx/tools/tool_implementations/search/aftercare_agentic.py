"""Bounded, read-only tool bundle for opt-in aftercare Agents."""

import json
from collections.abc import Sequence
from threading import Lock
from typing import Any

from pydantic import BaseModel, ConfigDict

from onyx.chat.emitter import Emitter
from onyx.llm.models import ToolDefinition
from onyx.server.query_and_chat.placement import Placement
from onyx.server.query_and_chat.streaming_models import (
    CustomToolDelta,
    CustomToolStart,
    Packet,
)
from onyx.tools.interface import Tool
from onyx.tools.models import SearchToolOverrideKwargs, ToolCallException, ToolResponse
from onyx.tools.tool_implementations.search.aftercare_agentic_state import (
    AgentToolBudget,
    date_interval,
    user_date_context,
)
from onyx.tools.tool_implementations.search.search_tool import SearchTool


class DateArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    start_date: str
    end_date: str


class AgenticSearchTool(SearchTool):
    """Retain the native SearchTool, including ACLs and citation responses."""

    budget: AgentToolBudget
    date_tool: "AftercareDateTool"

    @property
    def description(self) -> str:
        return "查询模拟售后政策、保修和客服SOP。知道站点和问题即可查询一般政策；个案按已有信息查询，不要求订单号。支持最多3条查询，证据不足可改写补搜。"

    def tool_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters={
                "type": "object",
                "properties": {
                    "queries": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 3,
                        "description": "1到3条具体查询，包含站点和业务主题，例如日本站退款发起流程。",
                    }
                },
                "required": ["queries"],
                "additionalProperties": False,
            },
        )

    def run(
        self,
        placement: Placement,
        override_kwargs: SearchToolOverrideKwargs,
        **llm_kwargs: Any,
    ) -> ToolResponse:
        queries = llm_kwargs.get("queries")
        if (
            not isinstance(queries, list)
            or not 1 <= len(queries) <= 3
            or any(
                not isinstance(query, str) or not query.strip() or len(query) > 500
                for query in queries
            )
        ):
            raise ToolCallException(
                "Invalid aftercare queries",
                "queries必须是1到3条非空字符串，每条不超过500字符。",
            )
        normalized = sorted({" ".join(query.split()).casefold() for query in queries})
        try:
            self.budget.claim(self.name, {"queries": normalized})
        except ValueError as error:
            raise ToolCallException("Aftercare budget guard", str(error)) from error
        self.date_tool.add_user_sources(
            [
                row.message
                for row in (override_kwargs.message_history or [])
                if row.message_type.value == "user" and row.message
            ]
        )
        response = super().run(
            placement,
            override_kwargs.model_copy(update={"max_llm_chunks": 5}),
            **llm_kwargs,
        )
        self.date_tool.add_sources([response.llm_facing_response])
        return response


class AftercareDateTool(Tool[None]):
    NAME = "aftercare_date_interval"

    def __init__(self, tool_id: int, emitter: Emitter, budget: AgentToolBudget) -> None:
        super().__init__(emitter)
        self._id = tool_id
        self.budget = budget
        self._source_lock = Lock()
        self._source_texts: list[str] = []
        self._date_notes: list[dict[str, str]] = []

    def add_sources(self, sources: Sequence[str]) -> None:
        with self._source_lock:
            self._source_texts.extend(sources)

    def add_user_sources(self, sources: Sequence[str]) -> None:
        notes = [
            row
            for text in sources
            for row in user_date_context(text)
            if row["date"] and row["basis"] == "stated_year_context"
        ]
        self.add_sources([*sources, "\n".join(row["date"] for row in notes)])
        with self._source_lock:
            self._date_notes.extend(notes)

    @property
    def id(self) -> int:
        return self._id

    @property
    def name(self) -> str:
        return self.NAME

    @property
    def display_name(self) -> str:
        return "售后日期计算"

    @property
    def description(self) -> str:
        return "精确计算两个明确日期的自然日差。使用用户明确日期或已明确年份语境的规范化结果；跨年歧义不推断。结果不代表退货资格。"

    def tool_definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters={
                "type": "object",
                "properties": {
                    "start_date": {
                        "type": "string",
                        "description": "起始日期，如签收日，YYYY-MM-DD",
                    },
                    "end_date": {
                        "type": "string",
                        "description": "结束日期，如申请日，YYYY-MM-DD",
                    },
                },
                "required": ["start_date", "end_date"],
                "additionalProperties": False,
            },
        )

    def emit_start(self, placement: Placement) -> None:
        self.emitter.emit(
            Packet(
                placement=placement,
                obj=CustomToolStart(tool_name=self.display_name, tool_id=self.id),
            )
        )

    def run(
        self, placement: Placement, override_kwargs: None, **llm_kwargs: Any
    ) -> ToolResponse:
        _ = override_kwargs
        try:
            arguments = DateArguments.model_validate(llm_kwargs)
            with self._source_lock:
                sources = list(self._source_texts)
                notes = list(self._date_notes)
            result = date_interval(arguments.start_date, arguments.end_date, sources)
            assumptions = list(
                dict.fromkeys(
                    f"{row['text']}按用户明确年份语境展开为{row['date']}"
                    for row in notes
                    if row["date"] in {arguments.start_date, arguments.end_date}
                )
            )
            if assumptions:
                result["date_assumptions"] = "；".join(assumptions)
            self.budget.claim(self.name, arguments.model_dump())
        except ValueError as error:
            raise ToolCallException(
                "Invalid aftercare date arguments", str(error)
            ) from error
        encoded = json.dumps(result, ensure_ascii=False)
        self.emitter.emit(
            Packet(
                placement=placement,
                obj=CustomToolDelta(
                    tool_name=self.display_name,
                    tool_id=self.id,
                    response_type="json",
                    data=result,
                ),
            )
        )
        return ToolResponse(rich_response=encoded, llm_facing_response=encoded)
