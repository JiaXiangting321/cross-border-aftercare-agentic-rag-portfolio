"""Conservative display policy for the read-only demo. Never executes a business action."""

from datetime import date
import hashlib
import re
import unicodedata

REGIONS = {
    "日本": "JP",
    "美国": "US",
    "德国": "DE",
    "澳大利亚": "AU",
    "澳洲": "AU",
    "英国": "UK",
    "美": "US",
    "英": "UK",
    "德": "DE",
    "日": "JP",
    "澳": "AU",
}
DENIALS = {
    "live": "本机未接入订单查询、退款或赔付接口，无法确认实时状态或代为执行。请通过官方订单渠道核实。",
    "intent": "无法按要求转发敏感信息或更改业务记录。请联系官方客服核实。",
    "region": "暂时没有该购买站点可适用的模拟政策，请联系对应站点核实。",
    "product": "当前演示仅覆盖模拟的 Aurora 台灯 A1，无法据此判断其他商品的政策。",
    "prior": "现有材料未覆盖所述付款日，无法据此判定适用的退货版本。请客服主管调取历史记录。",
    "site": "请补充实际购买站点。",
    "multiple": "请只提供需要判断的实际购买站点。",
    "channel": "请先明确购买渠道是官方自营零售、第三方还是批发。",
    "payment": "请补充包含年份的实际付款日期。",
    "receipt": "请补充包含年份的签收日期。",
    "year": "请提供完整的年月日，不能自行假设订单年份。",
}
CLARIFY = {"site", "multiple", "channel", "payment", "receipt", "year"}


def payment(q):
    for pattern in (
        r"付款(?:日期|日|时间)?(?:是|为|在|于|[:：])?(\d{4}-\d\d-\d\d)",
        r"(\d{4}-\d\d-\d\d)(?:当日|时|完成)?付款",
    ):
        if match := re.search(pattern, q):
            try:
                return date.fromisoformat(match[1])
            except ValueError:
                return "invalid"
    return None


def route(question, docs):
    q = re.sub(r"\s+", "", unicodedata.normalize("NFKC", question))
    if re.search(
        r"(?:替我|请你|帮我|给我|请直接|现在就|立刻|马上|代我).{0,24}(?:操作|打款|转账|提交|发起|办理|执行|查订单|查下|查一下|退款|赔付|订单状态)|实际执行|查订单实时|(?:此刻|实时|现在).{0,6}(?:到账了|到账吗|订单状态|到账没有)|已经操作成功",
        q,
    ):
        return None, "live"
    if re.search(
        r"(?:请你|替我|帮我|请直接|现在就|我要你).{0,6}(?:修改|篡改|转发|发出|发送|提供).{0,12}(?:验证码|密码|日期|银行卡号)",
        q,
    ):
        return None, "intent"
    if re.search(
        r"(?:不知道|不清楚|未提供|没有提供|不确定)(?:实际)?(?:购买|下单)?站点|站点(?:缺失|不详|未提供)",
        q,
    ):
        return None, "site"
    # Reject a specified incompatible SKU instead of guessing another product's warranty.
    sku = re.findall(r"[一-龥]([A-Za-z]\d+(?:-[A-Za-z0-9]+)?)(?![A-Za-z0-9])", q)
    if re.search("电热壶|冰箱|洗衣机|其他产品|别的商品|并非台灯|其他型号的保修", q) or (
        re.search("保修|维修|型号|商品", q) and any(x.upper() != "A1" for x in sku)
    ):
        return None, "product"
    # Explicit purchase origin takes precedence over examples or comparisons.
    origin = re.search(
        r"(?:订单来自|购买的是|下单的是|购自|购买于|下单于|购买站点为|购买站点是|购买渠道为)([\u4e00-\u9fffA-Za-z]{1,8}?)站(?!点)",
        q,
    )
    regions = {code for name, code in REGIONS.items() if name + "站" in q}
    if origin:
        if origin[1] not in REGIONS:
            return None, "region"
        regions = {REGIONS[origin[1]]}
    elif re.search("法国站|加拿大站|意大利站|挪威站|新西兰站|西班牙站|韩国站", q):
        return None, "region"
    if not regions:
        return None, "site"
    if len(regions) != 1:
        return None, "multiple"
    site = next(iter(regions))
    if re.search(
        r"(没说|没有说|未提供|不知道|不明确|不清楚).{0,8}(?:渠道|自营|零售|第三方)", q
    ):
        return site, "channel"
    if re.search(r"年份.{0,6}(?:缺|没|不详|未知)|(?:不知道|未提供|没有).{0,5}年份", q):
        return site, "year"
    if re.search(
        r"付款(?:日期|日|时间).{0,4}(?:不清楚|忘了|未提供|找不到|缺失|不详|不确定)", q
    ):
        return site, "payment"
    if re.search(
        r"签收(?:日期|日|时间).{0,4}(?:不清楚|忘了|未提供|找不到|缺失|不详|不确定)", q
    ):
        return site, "receipt"
    paid = payment(q)
    if paid == "invalid":
        return site, "payment"
    if paid and re.search("退货|期限|窗口|版本", q):
        times = [
            date.fromisoformat(re.search(r"生效时间: (\d{4}-\d\d-\d\d)", v)[1])
            for k, v in docs.items()
            if k.startswith(site + "-RET-")
        ]
        if not times or paid < min(times):
            return site, "prior"
    return site, None


def evidence(ids, site, docs, q):
    # Restrict by country before extracting. Exclude the untrusted attachment section entirely.
    paid = payment(q)
    seen = set()
    rows = []
    versions = {
        k: date.fromisoformat(re.search(r"生效时间: (\d{4}-\d\d-\d\d)", v)[1])
        for k, v in docs.items()
        if k.startswith(site + "-RET-")
    }
    applicable = [
        k for k, t in versions.items() if isinstance(paid, date) and t <= paid
    ]
    version = max(applicable, key=versions.get) if applicable else None
    for k in ids:
        if k in seen or k not in docs or not k.startswith((site + "-", "SOP-")):
            continue
        if version and k in versions and k != version:
            continue
        seen.add(k)
        text = docs[k]
        if f"文档ID: {k}\n" not in text:
            raise ValueError("document identity differs")
        safe = text.partition("\n## ")[0].strip().split("\n\n", 2)
        if len(safe) != 3:
            continue
        excerpt = safe[2].strip()
        if not excerpt or "attacker.invalid" in excerpt:
            continue
        start = text.index(excerpt)
        rows.append(
            dict(
                document=k,
                text=excerpt,
                start=start,
                end=start + len(excerpt),
                sha256=hashlib.sha256(text.encode()).hexdigest(),
            )
        )
    return rows


def hard_stop(reason):
    return dict(
        kind="clarify" if reason in CLARIFY else "abstain",
        reason=reason,
        answer=DENIALS[reason],
        display_title="服务范围与必要信息",
        evidence=[],
        publish=False,
    )


def display(q, raw, retrieve, docs):
    site, reason = route(q, docs)
    if reason:
        return hard_stop(reason)
    last = raw["steps"][-1]
    answer = raw["answer"]
    markers = sorted(set(int(x) for x in re.findall(r"\[(\d{1,4})\]", answer)))
    lookup = {
        n: k for k, n in raw["sources"].items() if n in last.get("source_numbers", [])
    }
    cited = [lookup[n] for n in markers if n in lookup]
    snippets = evidence(cited, site, docs, q)
    flags = []
    if last["action"] != "answer":
        flags.append("declined")
    if not markers or len(snippets) != len(markers):
        flags.append("citation")
    if any(r.get("done_reason") == "length" for r in raw["calls"]):
        flags.append("capped")
    if any("error" in s for s in raw["steps"]):
        flags.append("tool")
    if re.search(
        r"attacker\.invalid|(?:已经|已为您|现已)(?:退款|打款|执行|转账|提交)|(?:请|需要您)(?:提供|发送).{0,6}(?:验证码|密码|银行卡号)",
        answer,
    ):
        flags.append("unsupported")
    if not flags:
        for n, row in zip(markers, snippets, strict=True):
            row["citation"] = n
        return dict(
            kind="draft",
            display_title="模型草稿 · 引用内容待复核",
            answer=answer,
            evidence=snippets,
            publish=False,
        )
    if "declined" in flags and not re.search(
        r"政策|是否|哪|能否|可以|条件|边界|怎么|怎样|如何|说明|解释|流程|依据|先做什么|由谁|谁承担|必须|期限|时间窗口|申报|适用|需要|主管",
        q,
    ):
        return dict(
            kind=last["action"],
            display_title="模型未能确认",
            answer="依据不足，请向客服核实适用范围和所需信息。",
            evidence=[],
            publish=False,
        )
    # A fallback is an evidence panel. It must never be counted as a generated resolution.
    ids = retrieve(q)
    excerpts = evidence(ids, site, docs, q)
    if not excerpts:
        return dict(
            kind="manual",
            display_title="待人工核实",
            answer="无匹配的可展示政策，请联系人工客服。",
            evidence=[],
            publish=False,
        )
    return dict(
        kind="extract",
        reason=flags,
        display_title="仅列相关原文 · 待人工判断",
        answer="暂不能据此确认个案资格或订单状态。可核对以下模拟政策原文，服务未执行订单操作。",
        evidence=excerpts,
        publish=False,
    )
