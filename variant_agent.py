"""
variant_agent.py - a small AI agent that researches one genetic variant.

How it works:
  1. We wrap our two plain functions (from variant_tools.py) as "tools".
     A tool is just a function plus a name and a description the model reads.
  2. We give the language model those tools and a set of instructions.
  3. The model decides which tools to call, reads the results, and may call
     more tools, looping until it has enough to write its summary.
     That loop (think -> call tool -> read result -> repeat) is what makes
     it an "agent" rather than a single question and answer.

Setup (once per Terminal window):
    source .venv/bin/activate
    export ANTHROPIC_API_KEY="your-key-here"     # never commit this

Run:
    python variant_agent.py rs80357906
"""

import os
import sys
import json

from langchain_core.tools import tool
from langchain_anthropic import ChatAnthropic

import variant_tools

# The model to use. Haiku is the small, inexpensive model, which is fine for
# a learning project. You can try a larger one by setting VARIANT_AGENT_MODEL.
MODEL = os.environ.get("VARIANT_AGENT_MODEL", "claude-haiku-5-5")


# --------------------------------------------------------------------------
# 1. Tools
# The @tool decorator turns a function into something the model can call.
# The docstring is important: it is what the model reads to decide WHEN to
# use the tool and WHAT to pass in. Write it like instructions to a colleague.
# --------------------------------------------------------------------------
@tool
def clinvar(rsid: str) -> str:
    """Look up a variant in ClinVar by dbSNP rsID (for example 'rs80357906').
    Returns only ClinVar records whose dbSNP cross-reference exactly matches
    the rsID, with classification, review status, date last evaluated and
    gene. 'skipped_non_matching' counts records that mention the rsID but
    describe a different variant."""
    return json.dumps(variant_tools.clinvar_lookup(rsid))


@tool
def gnomad(rsid: str) -> str:
    """Look up a variant in gnomAD v4 by dbSNP rsID (for example 'rs80357906').
    Returns the GRCh38 variant ID and the allele frequency (af), allele
    count (ac) and allele number (an) in gnomAD exomes and genomes."""
    return json.dumps(variant_tools.gnomad_lookup(rsid))


TOOLS = [clinvar, gnomad]


# --------------------------------------------------------------------------
# 2. Instructions (the "system prompt")
# This shapes how the agent behaves. Being explicit about what NOT to do
# (invent facts, give medical advice) matters as much as what to do.
# --------------------------------------------------------------------------
SYSTEM_PROMPT = """You are a research assistant that summarizes public evidence
about a single human genetic variant for a bioinformatics scientist.

For each request:
- Call BOTH tools (clinvar and gnomad) for the variant before writing anything.
- Base every statement only on what the tools returned. If a tool found nothing
  or returned an error, say so plainly; never fill gaps from memory.
- Report: gene, ClinVar classification(s) and review status, gnomAD allele
  frequency (exomes and genomes), and whether the population frequency is
  consistent with the ClinVar classification (a very common variant is
  unlikely to cause a rare severe disease).
- Point out conflicts, such as ClinVar records that disagree with each other.
- Keep it under 200 words. This is a research summary, not medical advice.
- Do not add background facts about the gene unless a tool returned them."""


# --------------------------------------------------------------------------
# 3. Build the agent
# LangChain's create_agent wires the model, tools and prompt into the
# think -> tool -> think loop. Older versions call it create_react_agent,
# in LangGraph, so we try both.
# --------------------------------------------------------------------------
def build_agent():
    model = ChatAnthropic(model=MODEL)
    try:
        from langchain.agents import create_agent
        return create_agent(model=model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)
    except ImportError:
        from langgraph.prebuilt import create_react_agent
        return create_react_agent(model, TOOLS, prompt=SYSTEM_PROMPT)


def message_text(msg):
    """Message content can be a plain string or a list of blocks; get the text."""
    content = msg.content
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content
                   if isinstance(b, dict) and b.get("type") == "text")


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Please set ANTHROPIC_API_KEY first (see the top of this file).")

    rsid = sys.argv[1] if len(sys.argv) > 1 else "rs80357906"
    agent = build_agent()

    result = agent.invoke(
        {"messages": [{"role": "user",
                       "content": f"Summarize the evidence for variant {rsid}."}]}
    )

    # Print every step so you can SEE the agent's loop, not just the answer.
    print("=" * 60)
    for msg in result["messages"]:
        kind = msg.type  # 'human', 'ai' or 'tool'
        if kind == "ai" and getattr(msg, "tool_calls", None):
            for call in msg.tool_calls:
                print(f"[agent decides] call {call['name']}({call['args']})")
        elif kind == "tool":
            preview = message_text(msg)[:300]
            print(f"[tool returns]  {msg.name}: {preview}...")
        elif kind == "ai":
            print("\n[final summary]\n" + message_text(msg))
    print("=" * 60)


if __name__ == "__main__":
    main()
