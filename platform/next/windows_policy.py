"""Structured date facts based on explicit input labels and retrieved policy text only."""

from datetime import date
import re
from evidence_guard import payment, route


def label(q, key):
    matches = re.findall(
        key + r"(?:日期|日|时间)?(?:为|是|在|于|[:：])?(\d{4}-\d\d-\d\d)", q
    )
    matches.extend(re.findall(r"(\d{4}-\d\d-\d\d)(?:当日|已|完成)?" + key, q))
    if len(set(matches)) > 1:
        raise ValueError("ambiguous dates")
    return date.fromisoformat(matches[0]) if matches else None


def intervals(q, ids, docs):
    site, reason = route(q, docs)
    if not site or reason or re.search("批发|第三方商家|第三方卖家", q):
        return []
    try:
        start = label(q, "签收")
        end = label(q, "申请")
        failure = label(q, "故障")
        shared = re.search(r"签收日期和申请日期都[是为](\d{4}-\d\d-\d\d)", q)
        if shared:
            start = end = date.fromisoformat(shared[1])
        inquiry = label(q, "查询发起")
        check = label(q, "核对")
        paid = payment(q)
        if len(set(re.findall(r"\d{4}-\d\d-\d\d", q))) > len(
            {t for t in (start, end, failure, inquiry, check, paid) if t}
        ):
            return []
        if failure and end and failure != end:
            return []
        if start and paid and paid > start:
            return []
    except (TypeError, ValueError):
        return []
    output = []
    for key in dict.fromkeys(ids):
        if key not in docs or not key.startswith(site + "-"):
            continue
        source = docs[key]
        region = key.split("-", 1)[1]
        if region == "LOGISTICS":
            if not inquiry or not check:
                continue
            a, b = inquiry, check
            m = re.search(r"查询发起后满(\d+)个自然日", source)
            op = ">="
        elif region == "WARRANTY" or region.startswith("RET-"):
            a, b = start, end or failure
            if not a or not b:
                continue
            if region.startswith("RET-"):
                if not paid:
                    continue
                span = re.search(
                    r"付款日期在(\d{4}-\d\d-\d\d)至(\d{4}-\d\d-\d\d)", source
                )
                since = re.search(r"付款日期不早于(\d{4}-\d\d-\d\d)", source)
                if not (
                    (
                        span
                        and date.fromisoformat(span[1])
                        <= paid
                        <= date.fromisoformat(span[2])
                    )
                    or (since and date.fromisoformat(since[1]) <= paid)
                ):
                    continue
            elif not failure and not re.search(r"保修|维修", q):
                continue
            m = re.search(r"日期差不超过(\d+)天", source)
            op = "<="
        else:
            continue
        if not m or a > b:
            continue
        elapsed = (b - a).days
        limit = int(m[1])
        output.append(
            dict(
                document=key,
                start_date=a.isoformat(),
                end_date=b.isoformat(),
                elapsed_days=elapsed,
                operator=op,
                limit=limit,
                satisfied=elapsed <= limit if op == "<=" else elapsed >= limit,
                clause=m[0],
                end_is_fault=bool(failure and b == failure),
            )
        )
    return output


def explain(items):
    lines = []
    for x in items:
        point = (
            "故障日"
            if x["end_is_fault"]
            else "核对日"
            if x["operator"] == ">="
            else "申请日"
        )
        outcome = (
            ("已达到" if x["satisfied"] else "未达到")
            if x["operator"] == ">="
            else ("未超过" if x["satisfied"] else "已超过")
        )
        lines.append(
            f"{x['document']}　{x['start_date']} 至{point} {x['end_date']} 相隔 {x['elapsed_days']} 天，{outcome} {x['limit']} 天的时间条件。"
        )
    return (
        "\n".join(lines + ["以上只核算时间条件，个案资格仍需核实。"]) if lines else ""
    )
