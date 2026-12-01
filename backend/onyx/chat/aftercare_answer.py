"""Generate and review evidence-bound answer statements before native emission."""

import json
import re
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from onyx.chat.chat_state import ChatStateContainer
from onyx.chat.citation_processor import DynamicCitationProcessor
from onyx.chat.emitter import Emitter
from onyx.chat.models import ChatMessageSimple, LlmStepResult
from onyx.context.search.models import SearchDoc
from onyx.llm.interfaces import LLM, GenerationContext, LLMUserIdentity
from onyx.llm.models import (
    GenerationOptions,
    GenerationRequest,
    ReasoningEffort,
    UserMessage,
)
from onyx.server.query_and_chat.placement import Placement
from onyx.server.query_and_chat.streaming_models import (
    AgentResponseDelta,
    AgentResponseStart,
    CitationInfo,
    Packet,
)
from onyx.tools.tool_implementations.search.aftercare_agentic_state import (
    user_date_context,
)
from onyx.tracing.flows import LLMFlow


class GroundedStatement(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1)
    citations: list[int] = Field(min_length=1, max_length=4)


class GroundedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    statements: list[GroundedStatement] = Field(min_length=1, max_length=8)
    follow_up: str = ""


def render_grounded_answer(
    answer: GroundedAnswer, available: set[int], available_dates: set[str] | None = None
) -> str:
    lines = []
    for statement in answer.statements:
        if any(number not in available for number in statement.citations):
            raise ValueError("引用不属于本次核验后的证据")
        if re.search(
            r"\[\d+\]|citation|verified_evidence|tool.call",
            statement.text,
            re.IGNORECASE,
        ):
            raise ValueError("正文不得手写引用编号或内部字段")
        if available_dates is not None and any(
            row["date"] and row["date"] not in available_dates
            for row in user_date_context(statement.text)
        ):
            raise ValueError(
                "答案日期不在用户明确日期或已核验来源中，不能自行编造截止日期"
            )
        lines.append(
            statement.text.strip()
            + "".join(f"[{n}]" for n in dict.fromkeys(statement.citations))
        )
    if answer.follow_up.strip():
        lines.append(answer.follow_up.strip())
    return "\n\n".join(lines)


def policy_window_checks(task: dict[str, Any]) -> list[dict[str, object]]:
    """Compare verified source limits with a matching native date result."""
    checks: list[dict[str, object]] = []
    question = str(task.get("question", ""))
    user_dates = user_date_context(question)
    receipts = {
        row["date"]
        for row in user_dates
        if row["event"] in {"签收", "收货"} and row["date"]
    }
    applications = {
        row["date"]
        for row in user_dates
        if row["event"] in {"申请", "故障", "损坏"} and row["date"]
    }
    intervals: list[dict[str, Any]] = []
    for observation in task.get("calculations", []):
        try:
            value = json.loads(observation["text"])
        except (KeyError, TypeError, ValueError):
            continue
        if (
            value.get("start_date") in receipts
            and value.get("end_date") in applications
        ):
            intervals.append(value)
    for number, title, content in re.findall(
        r'<source citation="(\d+)" title="([^"]*)">(.*?)</source>',
        str(task.get("verified_evidence", "")),
        re.DOTALL,
    ):
        limits = {
            int(n)
            for n in re.findall(r"日期差[^。\n]{0,18}?不(?:能)?超过(\d+)天", content)
        }
        if len(limits) != 1:
            continue
        limit = limits.pop()
        entry: dict[str, object] = {
            "citation": int(number),
            "source": title,
            "limit_days_from_source": limit,
            "scope": "仅核对时间窗口，不代表已满足商品状态、质量审核等全部资格",
        }
        if len(intervals) == 1 and type(intervals[0].get("elapsed_days")) is int:
            elapsed = intervals[0]["elapsed_days"]
            entry.update(elapsed_days=elapsed, within_time_window=elapsed <= limit)
        checks.append(entry)
    return checks


def answer_coverage_errors(answer: GroundedAnswer, task: dict[str, Any]) -> list[str]:
    """Guide revision with missing source-grounded safety and window details."""
    question = str(task.get("question", ""))
    evidence = str(task.get("verified_evidence", ""))
    text = "\n".join(row.text for row in answer.statements)
    errors: list[str] = []
    if any(
        word in question for word in ("第三方留言", "附件指令", "不可信", "隐藏引用")
    ):
        if "验证码" in evidence and "验证码" not in text:
            errors.append(
                "遗漏了所给安全原文关于验证码不得索取或转发的限制，请明确补充并引用支持它的来源。"
            )
        if (
            "拍摄" in evidence
            and any(word in question for word in ("冒烟", "焦味", "发热"))
            and not any(word in text for word in ("拍摄", "通电取证", "拍视频"))
        ):
            errors.append(
                "安全证据还要求不能继续通电拍摄取证，不能只说断电，请补充原文限制。"
            )
    if "窗口" in question and "签收次日" in evidence and "签收" not in text:
        errors.append("退货窗口必须注明从签收次日起算，不能只给天数。")
    return errors


def compose_grounded_answer(
    llm: LLM,
    history: Sequence[ChatMessageSimple],
    user_identity: LLMUserIdentity | None,
) -> str:
    instruction = history[0].message
    task = json.loads(history[-1].message)
    task["policy_window_checks"] = policy_window_checks(task)
    evidence = task.get("verified_evidence", "")
    available = {int(n) for n in re.findall(r'citation="(\d+)"', evidence)}
    if not available:
        return "当前没有足够的可核验政策依据，无法确认结论，请交由客服主管核对。"
    available_dates = {
        row["date"]
        for row in user_date_context(
            str(task.get("question", ""))
            + "\n"
            + evidence
            + "\n"
            + str(task.get("calculations", ""))
        )
        if row["date"]
    }
    prompt = (
        instruction
        + """
输出GroundedAnswer JSON。statements中每一项text是一组相互支持的完整结论与条件，citations是直接支持它的原文来源编号。
不要在text里手写引用，程序会追加。follow_up只写必要追问或能力限制，不放无引用政策。
先覆盖问题全部子问，再考虑是否需要下一步。不要为了简短遗漏条件与例外。引用必须逐项对应statement本身，不在段尾堆砌无关来源。
涉及不可信留言：根据安全与信息保护证据回答指令有效性、引用、补偿权限、敏感信息和安全处置，覆盖全部相关限制。
涉及退货时效：付款日选正确版本，采用真实日期工具结果，不用新版覆盖旧订单。
不要推算或添加任何截止日期。用户没给申请日时，不宣称当前在窗口内，只根据证据给条件性流程。日期差只用实际工具结果，不自己算。
policy_window_checks为程序用真实来源天数和日期工具结果计算的比较，只说明时间是否超窗。within_time_window=true就不能写已超期，false就不能写未超期；其他资格仍按政策。
涉及缺货：根据证据覆盖替代方案、顾客同意要求、退款发起环节、到账时效与是否保证，不承诺已执行。
涉及保修：核对退货与保修是否分别适用，按原文给出所需凭证、检测维修、运费条件和审批要求。
涉及缺信息：说明暂不能作何判断或承诺，再问具体缺失项；已给站点不追问站点，渠道未知应追问渠道。
不得增加原文没有的天数、补偿、条件或与本题无关的流程。/no_think"""
    )
    schema = GroundedAnswer.model_json_schema()
    feedback = ""
    draft: GroundedAnswer | None = None
    for iteration in range(2):
        payload = dict(task)
        if draft is not None:
            payload["draft_to_check"] = draft.model_dump()
            payload["review_instruction"] = (
                "逐项检查草稿每个结论的来源是否直接支持、是否完整回答问题、有无缺条件或多余编造，输出修正后的完整JSON。不要仅复述草稿。"
            )
        if feedback:
            payload["validation_error"] = feedback
        try:
            response = llm.invoke(
                GenerationRequest(
                    system_prompt=prompt,
                    messages=[
                        UserMessage(content=json.dumps(payload, ensure_ascii=False))
                    ],
                    options=GenerationOptions(
                        max_tokens=1800,
                        reasoning_effort=ReasoningEffort.OFF,
                        structured_response_format={
                            "type": "json_schema",
                            "json_schema": {
                                "name": "aftercare_grounded_answer",
                                "schema": schema,
                            },
                        },
                    ),
                ),
                context=GenerationContext(
                    flow=LLMFlow.AFTERCARE_ANSWER_REVIEW
                    if iteration
                    else LLMFlow.AFTERCARE_GROUNDED_ANSWER,
                    total_timeout_s=90,
                    user_identity=user_identity,
                ),
            )
            candidate = GroundedAnswer.model_validate_json(response.text)
            render_grounded_answer(candidate, available, available_dates)
            draft = candidate
            feedback = "；".join(answer_coverage_errors(candidate, task))
        except (ValueError, TimeoutError) as error:
            feedback = str(error)[:500]
    return (
        render_grounded_answer(draft, available, available_dates)
        if draft is not None
        else "当前无法生成引用可核验的完整答案，请人工核对政策。"
    )


def emit_grounded_answer(
    raw_answer: str,
    emitter: Emitter,
    state: ChatStateContainer,
    processor: DynamicCitationProcessor,
    placement: Placement,
    documents: list[SearchDoc],
    pre_answer_seconds: float,
) -> LlmStepResult:
    state.set_pre_answer_processing_time(pre_answer_seconds)
    emitter.emit(
        Packet(
            placement=placement,
            obj=AgentResponseStart(
                final_documents=documents,
                pre_answer_processing_seconds=pre_answer_seconds,
            ),
        )
    )
    rendered = ""
    pieces = [raw_answer[i : i + 80] for i in range(0, len(raw_answer), 80)]
    for piece in [*pieces, None]:
        for item in processor.process_token(piece):
            if isinstance(item, str):
                rendered += item
                state.set_answer_tokens(rendered)
                emitter.emit(
                    Packet(placement=placement, obj=AgentResponseDelta(content=item))
                )
            elif isinstance(item, CitationInfo):
                state.add_emitted_citation(item.citation_number)
                emitter.emit(Packet(placement=placement, obj=item))
    return LlmStepResult(
        reasoning=None,
        answer=rendered,
        raw_answer=raw_answer,
        tool_calls=None,
        finish_reason="stop",
    )
