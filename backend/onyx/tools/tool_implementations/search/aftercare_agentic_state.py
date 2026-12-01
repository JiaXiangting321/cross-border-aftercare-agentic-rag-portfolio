"""Pure date provenance and execution-budget checks for aftercare tools."""

import json
import re
from collections.abc import Mapping, Sequence
from datetime import date
from threading import Lock
from typing import Any


def is_aftercare_date_call(arguments: Mapping[str, object]) -> bool:
    """Discriminate the date function inside its shared native search Action."""
    return set(arguments) == {"start_date", "end_date"}


def replay_tool_name(name: str, arguments: Mapping[str, object]) -> str:
    if name == "internal_search" and is_aftercare_date_call(arguments):
        return "aftercare_date_interval"
    return name


class AgentToolBudget:
    """Count executions across the search/date bundle for one chat turn."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._seen: set[str] = set()
        self._counts: dict[str, int] = {}
        self._total = 0

    def claim(self, name: str, arguments: dict[str, Any]) -> None:
        key = json.dumps([name, arguments], ensure_ascii=False, sort_keys=True)
        with self._lock:
            if key in self._seen:
                raise ValueError(
                    "相同调用已经执行；请使用已有结果，或提出不同查询。不要重复调用。",
                )
            limit = 3 if name == "internal_search" else 2
            if self._total >= 4 or self._counts.get(name, 0) >= limit:
                raise ValueError(
                    "本轮工具预算已用完。停止调用；仅按已有证据回答，证据不足则追问或说明无法确认。",
                )
            self._seen.add(key)
            self._counts[name] = self._counts.get(name, 0) + 1
            self._total += 1


def user_date_context(text: str) -> list[dict[str, str]]:
    """Expand omitted years only within a stated, non-decreasing date context."""
    context: list[dict[str, str]] = []
    anchor: date | None = None
    pattern = r"(?<!\d)(?:(20\d{2})[-/年])?(\d{1,2})[-/月](\d{1,2})日?(?!\d)"
    for match in re.finditer(pattern, text):
        year, month, day = match.groups()
        basis = "explicit_year" if year else "stated_year_context"
        resolved = ""
        try:
            if year:
                value = date(int(year), int(month), int(day))
            elif anchor is not None and (int(month), int(day)) >= (
                anchor.month,
                anchor.day,
            ):
                value = date(anchor.year, int(month), int(day))
            else:
                raise ValueError("Missing or ambiguous year")
            resolved = value.isoformat()
            anchor = value
        except ValueError:
            anchor = None
            basis = "missing_or_ambiguous_year"
        before = text[max(0, match.start() - 16) : match.start()]
        after = re.split(
            r"[，,、。；;]", text[match.end() : match.end() + 20], maxsplit=1
        )[0]
        prefix = re.search(
            r"(付款|支付|下单|签收|收货|申请|故障|损坏)(?:日期|时间|日)?[为是：:\s]*$",
            before,
        )
        event = (
            prefix.group(1)
            if prefix
            else next(
                iter(re.findall(r"付款|支付|下单|签收|收货|申请|故障|损坏", after)), ""
            )
        )
        context.append(
            {
                "text": match.group(),
                "event": event,
                "date": resolved,
                "basis": basis,
                "event_context": text[max(0, match.start() - 6) : match.end() + 14],
            }
        )
    return context


def date_interval(
    start_date: str, end_date: str, source_texts: Sequence[str]
) -> dict[str, str | int]:
    values = [start_date, end_date]
    if any(not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) for value in values):
        raise ValueError("日期必须是YYYY-MM-DD，不允许猜测年份")
    start, end = (date.fromisoformat(value) for value in values)
    source_dates: set[date] = set()
    for source in source_texts:
        for year, month, day in re.findall(
            r"(?<!\d)(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})日?(?!\d)", source
        ):
            try:
                source_dates.add(date(int(year), int(month), int(day)))
            except ValueError:
                continue
    if start not in source_dates or end not in source_dates:
        raise ValueError(
            "日期必须完整出现在用户消息、明确年份语境的规范化结果或本轮检索证据中；请先补充信息或检索"
        )
    delta = (end - start).days
    if delta < 0:
        raise ValueError("end_date早于start_date，请核对日期语义")
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "elapsed_days": delta,
        "boundary": "calendar_date_difference",
        "limitation": "仅计算日期差，不决定政策版本、退货资格或保修资格；仍须核对引用政策。",
    }
