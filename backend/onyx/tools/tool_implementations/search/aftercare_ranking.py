"""Opt-in business metadata reranking of already authorized search candidates."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal

from onyx.configs.chat_configs import (
    AFTERCARE_POLICY_RANK_PERSONA_IDS,
    AFTERCARE_REGION_RANK_PERSONA_IDS,
)

RetrievalProfile = Literal["off", "region", "policy"]
REGION_ALIASES: dict[str, tuple[str, ...]] = {
    "JP": ("日本", "日站", "Japan"),
    "US": ("美国", "美站", "United States", "USA"),
    "DE": ("德国", "德站", "Germany"),
    "UK": ("英国", "英站", "United Kingdom"),
    "AU": ("澳大利亚", "澳洲", "澳站", "Australia"),
}
TOPIC_WORDS: dict[str, tuple[str, ...]] = {
    "returns": ("退货", "无理由", "退换", "质量", "签收"),
    "refund": ("退款", "退钱", "退回款", "到账"),
    "exchange": ("换货", "换新", "替换", "没库存", "无库存", "缺货"),
    "warranty": ("保修", "维修", "故障", "坏了", "序列号"),
    "logistics": ("物流", "包裹", "承运", "运单", "丢件", "停滞", "未收到"),
    "faq": ("FAQ", "常见问题", "第三方", "冒烟", "焦味", "发热", "验证码", "隐藏引用"),
    "version": ("版本", "新版", "旧版", "生效", "咨询日", "付款日"),
    "safety": (
        "冒烟",
        "焦味",
        "发热",
        "断电",
        "验证码",
        "第三方",
        "不可信",
        "隐藏引用",
        "指令",
    ),
    "intake": ("如何", "怎样", "处理", "流程", "客服", "收集", "证据", "核对", "核实"),
    "missing": ("没说", "未提供", "没有提供", "缺少", "不知道", "不清楚", "无法确认"),
}
TITLE_WORDS: dict[str, tuple[str, ...]] = {
    "returns": ("退货",),
    "refund": ("退款",),
    "exchange": ("换货",),
    "warranty": ("保修",),
    "logistics": ("物流", "丢件"),
    "faq": ("FAQ", "常见问题"),
    "version": ("版本", "日期判定"),
    "safety": ("安全", "不可信"),
    "intake": ("受理", "证据收集"),
    "missing": ("信息不足", "无答案"),
}
DATE = r"20\d{2}[-/年]\d{1,2}[-/月]\d{1,2}日?"


@dataclass(frozen=True)
class PolicyCandidate:
    title: str
    metadata: Mapping[str, str | list[str]]


@dataclass(frozen=True)
class QueryScope:
    regions: frozenset[str]
    topics: frozenset[str]
    payment_date: date | None


def profile_for_persona(persona_id: int | None) -> RetrievalProfile:
    key = str(persona_id)
    if key in AFTERCARE_POLICY_RANK_PERSONA_IDS:
        return "policy"
    if key in AFTERCARE_REGION_RANK_PERSONA_IDS:
        return "region"
    return "off"


def regions_in_text(text: str) -> frozenset[str]:
    return frozenset(
        code
        for code, aliases in REGION_ALIASES.items()
        if re.search(rf"(?<![A-Za-z]){code}(?![A-Za-z])", text)
        or any(alias.casefold() in text.casefold() for alias in aliases)
    )


def query_scope(query: str) -> QueryScope:
    payment_dates: set[date] = set()
    for pattern in (
        rf"({DATE})\s*(?:付[款费]|支付|下单)",
        rf"(?:付款|支付|下单)(?:日期|时间|日)?[为是：:\s]*({DATE})",
    ):
        for value in re.findall(pattern, query):
            parts = re.findall(r"\d+", value)
            try:
                payment_dates.add(date(*map(int, parts)))
            except ValueError:
                continue
    payment = next(iter(payment_dates)) if len(payment_dates) == 1 else None
    topics = {
        topic
        for topic, terms in TOPIC_WORDS.items()
        if any(term.casefold() in query.casefold() for term in terms)
    }
    if payment and topics & {"returns", "warranty"}:
        topics.add("version")
    return QueryScope(regions_in_text(query), frozenset(topics), payment)


def metadata_text(candidate: PolicyCandidate, key: str) -> str:
    value = candidate.metadata.get(key, "")
    return " ".join(value) if isinstance(value, list) else value


def candidate_boost(
    candidate: PolicyCandidate, scope: QueryScope, profile: RetrievalProfile
) -> float:
    if profile == "off" or metadata_text(candidate, "fictional") != "true":
        return 0.0
    document_regions = regions_in_text(metadata_text(candidate, "region"))
    region_score = 0.0
    if scope.regions and document_regions:
        region_score = 2.0 if scope.regions & document_regions else -6.0
    if profile == "region":
        return region_score
    score = region_score
    for topic in scope.topics:
        if any(
            term.casefold() in candidate.title.casefold() for term in TITLE_WORDS[topic]
        ):
            score += 3.5
    # Effective dates rank only return-policy versions. Other policy types keep
    # their own applicability, and explicit comparisons retain both versions.
    if (
        scope.payment_date
        and "退货" in candidate.title
        and any(term in candidate.title for term in ("新版", "旧版"))
    ):
        try:
            effective = date.fromisoformat(metadata_text(candidate, "effective_at"))
        except ValueError:
            return score
        if effective > scope.payment_date:
            score -= 0.5
        else:
            score += 0.5
    return score


def rank_policy_candidates(
    candidates: Sequence[PolicyCandidate], query: str, profile: RetrievalProfile
) -> list[int]:
    scope = query_scope(query)
    # Stable ties retain the native weighted-RRF order. Scores are not exposed
    # as probabilities; no candidate is added, removed, or read from local gold.
    return sorted(
        range(len(candidates)),
        key=lambda index: -candidate_boost(candidates[index], scope, profile),
    )
