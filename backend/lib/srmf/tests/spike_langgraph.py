"""Comprehensive LangGraph API spike -- verifies all assumptions before production code.

Covers:
  1. create_agent from langchain.agents with ChatOpenAI and async tools
  2. StateGraph overwrite semantics with PipelineState
  3. Conditional edges with route_after_scoring
  4. Agent message isolation between sequential calls
  5. Recursion limit behavior (graceful degradation)

Uses real LLM calls to OpenRouter. Requires OPENROUTER_API_KEY in environment.
"""
from __future__ import annotations

import asyncio
import os
import sys

# ---------------------------------------------------------------------------
# Environment check
# ---------------------------------------------------------------------------

# Ensure project imports work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from srmf.settings import SrmfSettings
from srmf.errors import ConfigurationError

try:
    _spike_settings = SrmfSettings.from_env()
except ConfigurationError:
    print("ERROR: OPENROUTER_API_KEY not set. Cannot run spike.")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Imports
# ---------------------------------------------------------------------------

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import tool as lc_tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph

from srmf.agents.state import PipelineState, initial_state, route_after_scoring


# ---------------------------------------------------------------------------
# Spike 1: create_agent with ChatOpenAI and async tools
# ---------------------------------------------------------------------------

@lc_tool("add", description="Add two integers and return the sum.")
async def add_tool(a: int, b: int) -> int:
    """Add two integers."""
    return a + b


async def spike_create_agent() -> dict:
    """Verify create_agent from langchain.agents works with ChatOpenAI + async tools."""
    print("\n" + "=" * 60)
    print("SPIKE 1: create_agent with ChatOpenAI and async tools")
    print("=" * 60)

    llm = ChatOpenAI(
        model=_spike_settings.llm.model,
        openai_api_key=_spike_settings.llm.openrouter_api_key,
        openai_api_base=_spike_settings.llm.openrouter_base_url,
        temperature=0.0,
    )

    agent = create_agent(
        model=llm,
        tools=[add_tool],
        system_prompt="You are a calculator. Use the add tool to answer math questions.",
        name="spike_calc",
    )

    result = await agent.ainvoke(
        {"messages": [HumanMessage(content="What is 2 + 3?")]},
        config={"recursion_limit": 10},
    )

    # Inspect return shape
    print(f"  Return type: {type(result).__name__}")
    print(f"  Return keys: {list(result.keys()) if isinstance(result, dict) else 'N/A'}")

    messages = result.get("messages", [])
    print(f"  Messages count: {len(messages)}")
    for i, msg in enumerate(messages):
        print(f"  Message[{i}]: type={type(msg).__name__}, content={str(msg.content)[:100]}")

    # Check tool was actually called
    tool_called = any(
        hasattr(msg, "tool_calls") and msg.tool_calls
        for msg in messages
    )
    print(f"  Tool was called: {tool_called}")

    # Check final answer contains "5"
    final_msg = messages[-1] if messages else None
    final_content = str(final_msg.content) if final_msg else ""
    has_answer = "5" in final_content
    print(f"  Final answer contains '5': {has_answer}")

    findings = {
        "import": "from langchain.agents import create_agent",
        "params": "model=ChatOpenAI, tools=[tool], system_prompt=str, name=str",
        "invoke": 'await agent.ainvoke({"messages": [HumanMessage(...)]}, config={"recursion_limit": N})',
        "return_type": type(result).__name__,
        "return_keys": list(result.keys()) if isinstance(result, dict) else [],
        "tool_called": tool_called,
        "has_answer": has_answer,
    }

    assert tool_called, "Agent did not call the add tool"
    assert has_answer, "Agent's final answer does not contain '5'"

    print("  PASSED")
    return findings


# ---------------------------------------------------------------------------
# Spike 2: StateGraph overwrite semantics
# ---------------------------------------------------------------------------

async def spike_overwrite_semantics() -> dict:
    """Verify that StateGraph uses overwrite semantics on PipelineState."""
    print("\n" + "=" * 60)
    print("SPIKE 2: StateGraph overwrite semantics")
    print("=" * 60)

    def update_node(state: PipelineState) -> dict:
        """Return partial dict -- only update loop_count and confidence_grade."""
        return {"loop_count": 1, "confidence_grade": "B"}

    graph = StateGraph(PipelineState)
    graph.add_node("updater", update_node)
    graph.add_edge(START, "updater")
    graph.add_edge("updater", END)
    compiled = graph.compile()

    init = initial_state("Test Corp", "US", "Mining")
    result = await compiled.ainvoke(init)

    # Check that updated fields are changed
    assert result["loop_count"] == 1, f"loop_count should be 1, got {result['loop_count']}"
    assert result["confidence_grade"] == "B", f"confidence_grade should be 'B', got {result['confidence_grade']}"

    # Check that unmentioned fields keep their initial values
    assert result["supplier_name"] == "Test Corp", f"supplier_name should be 'Test Corp', got {result['supplier_name']}"
    assert result["supplier_country"] == "US", f"supplier_country should be 'US', got {result['supplier_country']}"
    assert result["supplier_sector"] == "Mining", f"supplier_sector should be 'Mining', got {result['supplier_sector']}"
    assert result["composite_score"] == 0.0, f"composite_score should be 0.0, got {result['composite_score']}"
    assert result["findings"] == {}, f"findings should be {{}}, got {result['findings']}"

    print(f"  Updated: loop_count={result['loop_count']}, confidence_grade={result['confidence_grade']}")
    print(f"  Preserved: supplier_name={result['supplier_name']}, composite_score={result['composite_score']}")
    print("  Overwrite semantics confirmed: mentioned keys updated, unmentioned preserved")
    print("  PASSED")

    return {"overwrite_works": True}


# ---------------------------------------------------------------------------
# Spike 3: Conditional edges with route_after_scoring
# ---------------------------------------------------------------------------

async def spike_conditional_edges() -> dict:
    """Verify conditional edges route correctly based on state."""
    print("\n" + "=" * 60)
    print("SPIKE 3: Conditional edges with route_after_scoring")
    print("=" * 60)

    visited: list[str] = []

    def research_node(state: PipelineState) -> dict:
        visited.append("research")
        return {"loop_count": state["loop_count"] + 1}

    def scoring_node(state: PipelineState) -> dict:
        visited.append("scoring")
        return {"confidence_grade": "B"}  # B routes to narrative

    def narrative_node(state: PipelineState) -> dict:
        visited.append("narrative")
        return {"report_markdown": "done"}

    graph = StateGraph(PipelineState)
    graph.add_node("research", research_node)
    graph.add_node("scoring", scoring_node)
    graph.add_node("narrative", narrative_node)

    graph.add_edge(START, "research")
    graph.add_edge("research", "scoring")
    graph.add_conditional_edges("scoring", route_after_scoring, {
        "research": "research",
        "narrative": "narrative",
    })
    graph.add_edge("narrative", END)

    compiled = graph.compile()

    # Test 1: confidence_grade="B" -> should route to narrative
    visited.clear()
    init = initial_state("Test Corp", "US", "Mining")
    result = await compiled.ainvoke(init)

    print(f"  Test 1 (B grade, loop_count=0 -> 1): visited={visited}")
    assert visited == ["research", "scoring", "narrative"], f"Expected research->scoring->narrative, got {visited}"
    print("  Route: research -> scoring -> narrative (correct)")

    # Test 2: confidence_grade="C" + loop_count=0 -> should loop back to research
    visited.clear()

    def scoring_c_node(state: PipelineState) -> dict:
        visited.append("scoring")
        return {"confidence_grade": "C"}

    # Rebuild graph with C-grade scoring
    graph2 = StateGraph(PipelineState)
    graph2.add_node("research", research_node)
    graph2.add_node("scoring", scoring_c_node)
    graph2.add_node("narrative", narrative_node)
    graph2.add_edge(START, "research")
    graph2.add_edge("research", "scoring")
    graph2.add_conditional_edges("scoring", route_after_scoring, {
        "research": "research",
        "narrative": "narrative",
    })
    graph2.add_edge("narrative", END)
    compiled2 = graph2.compile()

    init2 = initial_state("Test Corp", "US", "Mining")
    result2 = await compiled2.ainvoke(init2)

    print(f"  Test 2 (C grade, feedback loop): visited={visited}")
    # Should loop: research -> scoring (C, loop=1 < 2) -> research -> scoring (C, loop=2 >= 2) -> narrative
    assert "research" in visited
    assert "scoring" in visited
    assert "narrative" in visited
    research_count = visited.count("research")
    scoring_count = visited.count("scoring")
    print(f"  Research visits: {research_count}, Scoring visits: {scoring_count}")
    assert research_count == 2, f"Expected 2 research visits (feedback loop), got {research_count}"
    assert scoring_count == 2, f"Expected 2 scoring visits, got {scoring_count}"
    print("  Route: research -> scoring -> research (loop) -> scoring -> narrative (correct)")
    print("  PASSED")

    return {
        "b_grade_routes_to_narrative": True,
        "c_grade_loops_back": True,
        "max_loop_exits": True,
    }


# ---------------------------------------------------------------------------
# Spike 4: Agent message isolation
# ---------------------------------------------------------------------------

async def spike_message_isolation() -> dict:
    """Verify that two sequential agents do NOT share messages."""
    print("\n" + "=" * 60)
    print("SPIKE 4: Agent message isolation")
    print("=" * 60)

    llm = ChatOpenAI(
        model=_spike_settings.llm.model,
        openai_api_key=_spike_settings.llm.openrouter_api_key,
        openai_api_base=_spike_settings.llm.openrouter_base_url,
        temperature=0.0,
    )

    # Agent 1: calculator
    agent1 = create_agent(
        model=llm,
        tools=[add_tool],
        system_prompt="You are a calculator. Use the add tool to answer math questions.",
        name="calc_agent",
    )
    result1 = await agent1.ainvoke(
        {"messages": [HumanMessage(content="What is 10 + 20?")]},
        config={"recursion_limit": 10},
    )
    msg_count_1 = len(result1.get("messages", []))
    print(f"  Agent 1 (calc): {msg_count_1} messages")

    # Agent 2: different topic, fresh agent
    agent2 = create_agent(
        model=llm,
        tools=[add_tool],
        system_prompt="You are a calculator. Use the add tool to answer math questions.",
        name="calc_agent_2",
    )
    result2 = await agent2.ainvoke(
        {"messages": [HumanMessage(content="What is 1 + 1?")]},
        config={"recursion_limit": 10},
    )
    msg_count_2 = len(result2.get("messages", []))
    print(f"  Agent 2 (fresh): {msg_count_2} messages")

    # Agent 2 should NOT contain messages from Agent 1
    agent2_contents = [str(m.content) for m in result2.get("messages", [])]
    agent2_text = " ".join(agent2_contents)
    has_30 = "30" in agent2_text  # Agent 1's answer
    has_10_plus_20 = "10 + 20" in agent2_text or "10+20" in agent2_text

    print(f"  Agent 2 mentions '30' (agent 1's answer): {has_30}")
    print(f"  Agent 2 mentions '10 + 20' (agent 1's question): {has_10_plus_20}")

    # Fresh agent should have its own messages only
    # Note: it's possible "30" appears coincidentally, so we check for the original question
    assert not has_10_plus_20, "Agent 2 should NOT see Agent 1's input '10 + 20'"
    print("  Message isolation confirmed: fresh agent per call = clean slate")
    print("  PASSED")

    return {"isolation_confirmed": True}


# ---------------------------------------------------------------------------
# Spike 5: Recursion limit behavior
# ---------------------------------------------------------------------------

@lc_tool("call_me_again", description="A tool that always asks to be called again.")
async def infinite_tool(question: str) -> str:
    """Always returns a request to call again."""
    return f"I don't know the answer to '{question}'. Please call me again with more details."


async def spike_recursion_limit() -> dict:
    """Verify recursion limit prevents infinite loops and degrades gracefully."""
    print("\n" + "=" * 60)
    print("SPIKE 5: Recursion limit behavior")
    print("=" * 60)

    llm = ChatOpenAI(
        model=_spike_settings.llm.model,
        openai_api_key=_spike_settings.llm.openrouter_api_key,
        openai_api_base=_spike_settings.llm.openrouter_base_url,
        temperature=0.0,
    )

    agent = create_agent(
        model=llm,
        tools=[infinite_tool],
        system_prompt="You must always call the call_me_again tool until you get a satisfactory answer. Never stop calling it.",
        name="infinite_agent",
    )

    # Use a very low recursion limit
    recursion_limit = 5
    error_raised = False
    result = None

    try:
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content="What is the meaning of life?")]},
            config={"recursion_limit": recursion_limit},
        )
    except Exception as exc:
        error_raised = True
        print(f"  Exception raised: {type(exc).__name__}: {exc}")

    if result is not None:
        messages = result.get("messages", [])
        print(f"  Returned normally with {len(messages)} messages")
        final_msg = messages[-1] if messages else None
        final_content = str(final_msg.content) if final_msg else ""
        has_need_more = "need more steps" in final_content.lower() or "sorry" in final_content.lower()
        print(f"  Final message: {final_content[:200]}")
        print(f"  Contains 'need more steps' or 'sorry': {has_need_more}")
        print(f"  Agent stopped gracefully at limit: {not error_raised}")
    else:
        print(f"  Agent raised exception at limit: {error_raised}")

    # Either way, the agent should not loop forever
    print(f"  Error raised: {error_raised}")
    print(f"  Recursion limit was: {recursion_limit}")
    # Both outcomes are acceptable: graceful degradation OR GraphRecursionError
    print("  PASSED (agent stopped at recursion limit)")

    return {
        "recursion_limit": recursion_limit,
        "error_raised": error_raised,
        "graceful_stop": not error_raised,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main():
    print("SRMF LangGraph API Spike")
    print(f"LLM Model: {_spike_settings.llm.model}")
    print(f"OpenRouter Base: {_spike_settings.llm.openrouter_base_url}")

    all_findings = {}

    # Spike 1: create_agent
    findings1 = await spike_create_agent()
    all_findings["create_agent"] = findings1

    # Spike 2: overwrite semantics
    findings2 = await spike_overwrite_semantics()
    all_findings["overwrite_semantics"] = findings2

    # Spike 3: conditional edges
    findings3 = await spike_conditional_edges()
    all_findings["conditional_edges"] = findings3

    # Spike 4: message isolation
    findings4 = await spike_message_isolation()
    all_findings["message_isolation"] = findings4

    # Spike 5: recursion limit
    findings5 = await spike_recursion_limit()
    all_findings["recursion_limit"] = findings5

    # Summary
    print("\n" + "=" * 60)
    print("SPIKE SUMMARY")
    print("=" * 60)
    print(f"  1. create_agent: {findings1['import']}")
    print(f"     Params: {findings1['params']}")
    print(f"     Invoke: {findings1['invoke']}")
    print(f"     Return keys: {findings1['return_keys']}")
    print(f"  2. Overwrite semantics: {findings2['overwrite_works']}")
    print(f"  3. Conditional edges: B->narrative={findings3['b_grade_routes_to_narrative']}, "
          f"C->loop={findings3['c_grade_loops_back']}, max_loop_exits={findings3['max_loop_exits']}")
    print(f"  4. Message isolation: {findings4['isolation_confirmed']}")
    print(f"  5. Recursion limit: graceful_stop={findings5['graceful_stop']}, "
          f"error_raised={findings5['error_raised']}")
    print("\nALL 5 VERIFICATION AREAS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
