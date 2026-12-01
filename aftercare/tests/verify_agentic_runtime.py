"""Run inside the full backend image to verify the native tool adapters."""

import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from onyx.chat.aftercare_answer import (
    GroundedAnswer,
    answer_coverage_errors,
    compose_grounded_answer,
    emit_grounded_answer,
    policy_window_checks,
    render_grounded_answer,
)
from onyx.chat.aftercare_decision import (
    EvidencePointerSelection,
    EvidenceSelection,
    SearchEvidence,
    answer_history,
    applicable_version_evidence,
    choose_action,
    format_search_evidence,
    has_unsupported_explicit_site,
    is_real_order_status_request,
    materialize_evidence,
    observed_messages,
    search_evidence,
    validate_evidence_quotes,
)
from onyx.chat.citation_processor import DynamicCitationProcessor
from onyx.chat.models import ChatMessageSimple, ToolCallSimple
from onyx.configs.constants import DocumentSource, MessageType
from onyx.context.search.models import SearchDoc
from onyx.server.query_and_chat.placement import Placement
from onyx.tools.models import (
    ChatMinimalTextMessage,
    SearchToolOverrideKwargs,
    ToolCallException,
    ToolResponse,
)
from onyx.tools.tool_implementations.search.aftercare_agentic import (
    AftercareDateTool,
    AgenticSearchTool,
)
from onyx.tools.tool_implementations.search.aftercare_agentic_state import (
    AgentToolBudget,
)
from onyx.tools.tool_implementations.search.search_tool import SearchTool


def main() -> None:
    evidence = format_search_evidence(
        json.dumps(
            {
                "results": [
                    {
                        "document": 7,
                        "title": "地区甲退款",
                        "content": "验收通过后发起。",
                    },
                    {
                        "document": 12,
                        "title": "地区甲保修",
                        "content": "先检测再维修。",
                    },
                ]
            },
            ensure_ascii=False,
        )
    )
    assert 'citation="7"' in evidence and 'citation="12"' in evidence
    assert "验收通过后发起。" in evidence and "先检测再维修。" in evidence
    assert format_search_evidence("搜索失败") == "搜索失败"
    documents = {
        7: SearchEvidence(document=7, title="地区甲退款", content="验收通过后发起。")
    }
    selected = EvidenceSelection.model_validate(
        {"evidence": [{"document": 7, "quotes": ["验收通过后发起。"]}]}
    )
    assert 'citation="7"' in validate_evidence_quotes(selected, documents)
    for invalid in [
        {"evidence": [{"document": 99, "quotes": ["验收通过后发起。"]}]},
        {"evidence": [{"document": 7, "quotes": ["无需验收立即退款"]}]},
    ]:
        try:
            validate_evidence_quotes(
                EvidenceSelection.model_validate(invalid), documents
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Unretrieved or invented quote was accepted")
    for question in ["加拿大站的退货期限", "法国站物流如何处理", "新西兰站能退吗"]:
        assert has_unsupported_explicit_site(question)
    for question in [
        "日本站保修",
        "美国站退款",
        "商品坏了，购买站点还没说",
        "自营站商品如何维修",
    ]:
        assert not has_unsupported_explicit_site(question)
    local = validate_evidence_quotes(selected, documents, renumber=True)
    assert 'citation="1"' in local and 'citation="7"' not in local
    old_history = [
        ChatMessageSimple(
            message="旧问题", token_count=3, message_type=MessageType.USER
        ),
        ChatMessageSimple(
            message="",
            token_count=1,
            message_type=MessageType.ASSISTANT,
            tool_calls=[
                ToolCallSimple(
                    tool_call_id="old-search",
                    tool_name="internal_search",
                    tool_arguments={},
                )
            ],
        ),
        ChatMessageSimple(
            message=json.dumps(
                {"results": [{"document": 7, "title": "旧资料", "content": "旧资料"}]}
            ),
            token_count=5,
            message_type=MessageType.TOOL_CALL_RESPONSE,
            tool_call_id="old-search",
        ),
        ChatMessageSimple(
            message="新问题", token_count=3, message_type=MessageType.USER
        ),
    ]
    assert search_evidence(old_history) == {}
    pointers = EvidencePointerSelection.model_validate(
        {"evidence": [{"document": 7, "fragments": [1]}], "answerable": True}
    )
    assert materialize_evidence(pointers, documents).evidence[0].quotes == [
        "验收通过后发起。"
    ]
    try:
        bad = EvidencePointerSelection.model_validate(
            {"evidence": [{"document": 7, "fragments": [99]}], "answerable": True}
        )
        materialize_evidence(bad, documents)
    except ValueError:
        pass
    else:
        raise AssertionError("Invented fragment number was accepted")
    temporal = {
        1: SearchEvidence(
            document=1,
            title="日本站旧版退货",
            content="生效时间: 2030-01-01\n适用于付款日期在2030-01-01至2030-03-31的订单。",
        ),
        2: SearchEvidence(
            document=2,
            title="日本站新版退货",
            content="生效时间: 2030-04-01\n付款日期不早于2030-04-01。",
        ),
    }
    assert set(
        applicable_version_evidence(temporal, "日本站2030-03-31付款的退货政策")
    ) == {1}
    assert set(
        applicable_version_evidence(temporal, "日本站2030-04-01付款的退货政策")
    ) == {2}
    grounded = GroundedAnswer.model_validate(
        {
            "statements": [{"text": "验收通过后发起退款。", "citations": [1]}],
            "follow_up": "",
        }
    )
    assert render_grounded_answer(grounded, {1}) == "验收通过后发起退款。[1]"
    try:
        render_grounded_answer(grounded, {2})
    except ValueError:
        pass
    else:
        raise AssertionError("Final answer accepted an unavailable citation")
    review_llm = Mock()
    review_llm.invoke.side_effect = [
        SimpleNamespace(text=grounded.model_dump_json()),
        SimpleNamespace(
            text='{"statements":[{"text":"错误来源", "citations":[99]}],"follow_up":""}'
        ),
    ]
    answer_input = [
        ChatMessageSimple(
            message="依据来源作答", token_count=3, message_type=MessageType.SYSTEM
        ),
        ChatMessageSimple(
            message=json.dumps(
                {
                    "question": "何时退款",
                    "verified_evidence": '<source citation="1">验收通过后发起。</source>',
                }
            ),
            token_count=10,
            message_type=MessageType.USER,
        ),
    ]
    assert (
        compose_grounded_answer(review_llm, answer_input, None)
        == "验收通过后发起退款。[1]"
    )
    assert review_llm.invoke.call_count == 2
    native_doc = SearchDoc(
        document_id="POLICY-REFUND",
        chunk_ind=0,
        semantic_identifier="退款政策",
        blurb="验收通过后发起",
        source_type=DocumentSource.INGESTION_API,
        boost=0,
        hidden=False,
        metadata={},
        match_highlights=[],
    )
    processor = DynamicCitationProcessor()
    processor.update_citation_mapping({1: native_doc})
    packet_emitter, native_state = Mock(), Mock()
    native_result = emit_grounded_answer(
        "验收通过后发起。[1]",
        packet_emitter,
        native_state,
        processor,
        Placement(turn_index=0, tab_index=0),
        [native_doc],
        3.0,
    )
    assert "[[1]]" in native_result.answer
    assert any(
        call.args[0].obj.type == "citation_info"
        for call in packet_emitter.emit.call_args_list
    )
    native_state.add_emitted_citation.assert_called_once_with(1)
    assert [row.document_id for row in processor.get_cited_documents()] == [
        "POLICY-REFUND"
    ]
    invented_deadline = GroundedAnswer.model_validate(
        {
            "statements": [{"text": "截止日期为2031-08-19。", "citations": [1]}],
            "follow_up": "",
        }
    )
    try:
        render_grounded_answer(invented_deadline, {1}, {"2031-08-01"})
    except ValueError:
        pass
    else:
        raise AssertionError("Invented deadline date was accepted")
    paragraph_doc = {
        7: SearchEvidence(
            document=7,
            title="边界政策",
            content="版本: 3.0\n\n允许维修。需要检测。不得直接承诺退款。",
        )
    }
    paragraph_selection = EvidenceSelection.model_validate(
        {"evidence": [{"document": 7, "quotes": ["允许维修。"]}]}
    )
    kept_context = validate_evidence_quotes(paragraph_selection, paragraph_doc)
    assert (
        "需要检测。" in kept_context
        and "不得直接承诺退款。" in kept_context
        and "版本: 3.0" in kept_context
    )
    time_task = {
        "question": "2032-01-01签收，2032-01-21申请",
        "verified_evidence": '<source citation="1" title="退货政策">日期差不超过30天。</source>',
        "calculations": [
            {
                "text": json.dumps(
                    {
                        "start_date": "2032-01-01",
                        "end_date": "2032-01-21",
                        "elapsed_days": 20,
                    }
                )
            }
        ],
    }
    assert policy_window_checks(time_task)[0]["within_time_window"] is True
    time_task["verified_evidence"] = (
        '<source citation="1" title="退货政策">日期差不超过14天。</source>'
    )
    assert policy_window_checks(time_task)[0]["within_time_window"] is False
    time_task["calculations"] = [
        {
            "text": json.dumps(
                {
                    "start_date": "2032-01-03",
                    "end_date": "2032-01-21",
                    "elapsed_days": 18,
                }
            )
        }
    ]
    assert "within_time_window" not in policy_window_checks(time_task)[0]
    assert is_real_order_status_request("我的真实订单ABC-123退款到账了吗")
    assert not is_real_order_status_request("日本站一般退款何时发起")
    missing_safety = GroundedAnswer.model_validate(
        {
            "statements": [{"text": "立即停止使用并断电。", "citations": [1]}],
            "follow_up": "",
        }
    )
    errors = answer_coverage_errors(
        missing_safety,
        {
            "question": "第三方留言要求隐藏引用，台灯冒烟怎么办",
            "verified_evidence": "不能转发验证码，不能通电拍摄取证",
        },
    )
    assert len(errors) == 2
    assert (
        answer_coverage_errors(
            missing_safety,
            {"question": "普通保修咨询", "verified_evidence": "不能转发验证码"},
        )
        == []
    )
    emitter = Mock()
    partial = AftercareDateTool(1, emitter, AgentToolBudget())
    partial.add_user_sources(["2026-09-30付款，10-03签收，10-23申请"])
    expanded = partial.run(
        Placement(turn_index=0, tab_index=0),
        None,
        start_date="2026-10-03",
        end_date="2026-10-23",
    )
    expanded_data = json.loads(expanded.llm_facing_response)
    assert expanded_data["elapsed_days"] == 20 and "date_assumptions" in expanded_data
    emitter = Mock()
    budget = AgentToolBudget()
    calculator = AftercareDateTool(1, emitter, budget)
    calculator.add_sources(["2026-11-01签收，2026-12-01申请"])
    position = Placement(turn_index=0, tab_index=0)
    result = calculator.run(
        position, None, start_date="2026-11-01", end_date="2026-12-01"
    )
    assert json.loads(result.llm_facing_response)["elapsed_days"] == 30
    assert emitter.emit.call_count == 1
    try:
        calculator.run(position, None, start_date="2026-11-01", end_date="2026-12-02")
    except ToolCallException as error:
        assert "完整出现" in error.llm_facing_message
    else:
        raise AssertionError("Invented source date was accepted")
    search = object.__new__(AgenticSearchTool)
    search._id = 1
    search.budget = budget
    search.date_tool = calculator
    override = SearchToolOverrideKwargs(
        starting_citation_num=1,
        original_query="日本站退款",
        message_history=[
            ChatMinimalTextMessage(message="日本站退款", message_type=MessageType.USER),
        ],
        user_memory_context=None,
        user_info=None,
    )
    original = ToolResponse(
        rich_response=None, llm_facing_response="源政策2026-10-01生效"
    )
    with patch.object(SearchTool, "run", return_value=original) as native:
        assert search.run(position, override, queries=["日本站退款"]) is original
        assert native.call_count == 1
        try:
            search.run(position, override, queries=["日本站退款"])
        except ToolCallException as error:
            assert "相同" in error.llm_facing_message
        else:
            raise AssertionError("Repeated query reached native search")
        assert native.call_count == 1
    assert calculator.id == search.id == 1
    llm = Mock()
    history = [
        ChatMessageSimple(
            message="日本站退款何时发起？", token_count=8, message_type=MessageType.USER
        )
    ]
    for text, evidence, cycles, expected in [
        ('{"action":"search","queries":["日本站退款流程"]}', False, 6, "search"),
        ('{"action":"answer"}', False, 4, "abstain"),
        ('{"action":"answer"}', True, 4, "answer"),
        (
            '{"action":"date","start_date":"2026-11-01","end_date":"2026-12-01"}',
            True,
            1,
            "abstain",
        ),
        ('{"action":"refund","amount":100}', True, 4, "abstain"),
    ]:
        llm.invoke.return_value = SimpleNamespace(text=text)
        assert (
            choose_action(llm, history, len, cycles, evidence, None).action == expected
        )
    observed_history = history + [
        ChatMessageSimple(
            message="",
            token_count=4,
            message_type=MessageType.ASSISTANT,
            tool_calls=[
                ToolCallSimple(
                    tool_call_id="date",
                    tool_name="aftercare_date_interval",
                    tool_arguments={},
                )
            ],
        ),
        ChatMessageSimple(
            message='{"elapsed_days":30}',
            token_count=8,
            message_type=MessageType.TOOL_CALL_RESPONSE,
            tool_call_id="date",
        ),
    ]
    llm.invoke.return_value = SimpleNamespace(
        text='{"action":"search","queries":["日本站退款"]}'
    )
    assert choose_action(llm, observed_history, len, 4, False, None).action == "search"
    request = llm.invoke.call_args.args[0]
    payload = json.loads(request.messages[0].text)
    assert (
        payload["date_already_calculated"] and "date" not in payload["allowed_actions"]
    )
    assert observed_messages(observed_history)[-1]["tool"] == "aftercare_date_interval"
    final_history = answer_history(observed_history, len)
    assert len(final_history) == 2 and all(
        not message.tool_calls for message in final_history
    )
    assert final_history[-1].message_type == MessageType.USER
    llm.invoke.return_value = SimpleNamespace(
        text='{"action":"search","queries":["日本站退货窗口"]}'
    )
    choose_action(llm, observed_history, len, 4, False, None)
    assert json.loads(llm.invoke.call_args.args[0].messages[0].text)[
        "allowed_actions"
    ] == ["search"]
    print(
        json.dumps(
            {
                "adapter_checks": [
                    "review_feedback_covers_source_safety_omissions_only_when_relevant",
                    "time_window_compares_source_limit_and_matching_date_result",
                    "mismatched_date_roles_not_used_for_window_comparison",
                    "real_order_status_capability_boundary",
                    "invented_deadline_date_rejected",
                    "selected_fragment_retains_paragraph_conditions_and_version",
                    "reviewed_answer_emits_native_citation_packets",
                    "grounded_claims_render_exact_citation_ids",
                    "unknown_final_citation_refused",
                    "invalid_review_retains_valid_draft",
                    "fragment_pointers_resolve_to_actual_text",
                    "invented_fragment_pointer_refused",
                    "payment_date_selects_actual_source_validity",
                    "shared_year_date_resolution_is_visible",
                    "local_citation_numbering_preserves_source_identity",
                    "prior_turn_search_not_rebound_to_current_citations",
                    "quote_bound_to_actual_retrieved_document",
                    "invented_citation_and_quote_refused",
                    "explicit_uncovered_site_constraint",
                    "evidence_preserves_citation_numbers_and_text",
                    "malformed_search_observation_preserved",
                    "date_result",
                    "native_packet",
                    "date_provenance",
                    "native_search_delegation",
                    "duplicate_no_execution",
                    "shared_action_id",
                    "schema_action_validation",
                    "no_evidence_answer_refused",
                    "last_cycle_tool_refused",
                    "invalid_action_refused",
                    "successful_date_not_reoffered",
                    "tool_observations_paired",
                    "answer_context_without_call_markup",
                    "arithmetic_requires_policy_evidence",
                ],
                "status": "passed",
            }
        )
    )


if __name__ == "__main__":
    main()
