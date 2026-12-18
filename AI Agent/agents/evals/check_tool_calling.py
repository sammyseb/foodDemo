"""
Check whether the configured model calls the search tool when asked.

Sends one question, with the real search tool from the MCP server and the
search agent's real instructions, and prints exactly what the model returned:
proper tool calls, or a text answer (sometimes a tool call written as text,
which the tool-calling layer doesn't recognise).

    LLM_PROVIDER=ollama python -m evals.check_tool_calling "Find Italian restaurants in Seattle"
"""

import asyncio
import json
import sys

from langchain_core.messages import HumanMessage, SystemMessage

from agents.factory import create_llm
from agents.search import SEARCH_PROMPT
from app.config import get_settings
from tools.factory import ToolFactory


async def main(question: str) -> None:
    settings = get_settings()
    tools = await ToolFactory(settings.mcp_server_url, settings.mcp_api_key).get_tools()
    print(f"Provider: {settings.llm_provider} | tools from MCP: {[t.name for t in tools]}\n")
    llm = create_llm(settings).bind_tools(tools)
    reply = await llm.ainvoke([SystemMessage(content=SEARCH_PROMPT), HumanMessage(content=question)])
    print("Structured tool calls:", json.dumps(reply.tool_calls, indent=2) if reply.tool_calls else "NONE")
    print("\nText reply:\n" + (reply.text or "(empty)"))
    if not reply.tool_calls and ('"name"' in reply.text or "<tool_call>" in reply.text):
        print("\n→ The model wrote a tool call as text instead of a structured call.")
    elif not reply.tool_calls:
        print("\n→ The model answered without using the tool.")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:]) or "Find Italian restaurants in Seattle"))
