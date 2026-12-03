"""A first look at Amazon Ergo 1.0 on Amazon Bedrock: latency, output speed, what "always reasons" costs, tool use,
and one small coding task that is then run.

    pip install -q -U boto3
    python3 first_look.py

It calls the Converse API through the global inference profile, so it works from any commercial Region that
supports the profile. A full run sends about a dozen requests and costs a few cents. Nothing is created in the account.

The code the model writes for section D is saved to a file and run in a separate Python process with an empty
environment, so it cannot see this session's AWS credentials.
"""
from __future__ import annotations

import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

MODEL = "global.amazon.ergo-1.0"
PRICE_IN, PRICE_OUT = 1.00, 3.00          # US dollars per million tokens, global profile, Bedrock model card, 3 Dec 2026
session = boto3.session.Session()
client = session.client("bedrock-runtime", config=Config(read_timeout=600, retries={"max_attempts": 2}))
spent = {"in": 0, "out": 0, "calls": 0}


def problem(error: Exception) -> str:
    if isinstance(error, ClientError):
        e = error.response
        return f"HTTP {e['ResponseMetadata']['HTTPStatusCode']} {e['Error'].get('Code')}: {e['Error'].get('Message', '')[:300]}"
    return f"{type(error).__name__}: {str(error)[:300]}"


def ask(prompt: str, effort: str | None = None, max_tokens: int = 8192, system: str | None = None, tools: list | None = None) -> dict:
    """One streamed Converse call. Returns timings, usage, the text and any tool call."""
    request = {"modelId": MODEL, "messages": [{"role": "user", "content": [{"text": prompt}]}], "inferenceConfig": {"maxTokens": max_tokens}}
    if system:
        request["system"] = [{"text": system}]
    if effort:
        request["additionalModelRequestFields"] = {"reasoning_effort": effort}
    if tools:
        request["toolConfig"] = {"tools": tools}
    started = time.perf_counter()
    first_any = first_text = None
    text, reasoning, tool_json, tool_name, usage, stop = [], [], [], None, {}, None
    stream = client.converse_stream(**request)["stream"]
    for event in stream:
        now = time.perf_counter() - started
        if "contentBlockStart" in event:
            start = event["contentBlockStart"].get("start", {})
            if "toolUse" in start:
                tool_name = start["toolUse"]["name"]
        elif "contentBlockDelta" in event:
            delta = event["contentBlockDelta"]["delta"]
            first_any = first_any if first_any is not None else now
            if "text" in delta:
                first_text = first_text if first_text is not None else now
                text.append(delta["text"])
            elif "reasoningContent" in delta:
                reasoning.append(delta["reasoningContent"].get("text", ""))
            elif "toolUse" in delta:
                tool_json.append(delta["toolUse"].get("input", ""))
        elif "messageStop" in event:
            stop = event["messageStop"].get("stopReason")
        elif "metadata" in event:
            usage = event["metadata"].get("usage", {})
    total = time.perf_counter() - started
    spent["in"] += usage.get("inputTokens", 0)
    spent["out"] += usage.get("outputTokens", 0)
    spent["calls"] += 1
    return {"total": total, "first_any": first_any, "first_text": first_text, "usage": usage, "stop": stop, "text": "".join(text),
            "reasoning_chars": len("".join(reasoning)), "tool": tool_name, "tool_input": "".join(tool_json)}


def line(label: str, r: dict) -> None:
    out = r["usage"].get("outputTokens", 0)
    rate = out / (r["total"] - (r["first_any"] or 0)) if out and r["total"] > (r["first_any"] or 0) else 0
    first = f"{r['first_any']:.2f}" if r["first_any"] is not None else "-"
    answer = f"{r['first_text']:.2f}" if r["first_text"] is not None else "-"
    cost = (r["usage"].get("inputTokens", 0) * PRICE_IN + out * PRICE_OUT) / 1e6
    print(f"{label}: first event {first} s, first answer text {answer} s, done {r['total']:.2f} s | tokens in {r['usage'].get('inputTokens')}, "
          f"out {out} | {rate:.0f} output tokens/s after the first event | ${cost:.5f} | stop {r['stop']}", flush=True)


def main() -> None:
    print("boto3", boto3.__version__, "| Region", session.region_name, "| model", MODEL, flush=True)

    print("\n## A. One request, no settings", flush=True)
    try:
        r = ask("In two sentences, what is a mixture-of-experts language model?")
    except Exception as error:
        print("first call:", problem(error))
        return
    line("default", r)
    print("answer:", r["text"].strip()[:400])
    print("usage as returned:", json.dumps(r["usage"]), "| summarized reasoning characters:", r["reasoning_chars"])

    print("\n## B. The cost of always reasoning: a one-word answer at each reasoning effort", flush=True)
    for effort in ("none", "low", "medium", "high", "max"):
        try:
            r = ask("Reply with the single word: ready", effort=effort)
            line(f"effort {effort}", r)
        except Exception as error:
            print(f"effort {effort}:", problem(error), flush=True)

    print("\n## C. Output speed on a long answer, three runs", flush=True)
    rates = []
    for run in range(3):
        try:
            r = ask("Write a detailed design note of about 900 words on idempotent message consumers for an at-least-once queue. Plain prose.", effort="low")
            line(f"run {run + 1}", r)
            out = r["usage"].get("outputTokens", 0)
            if out and r["first_any"] is not None:
                rates.append(out / (r["total"] - r["first_any"]))
        except Exception as error:
            print(f"run {run + 1}:", problem(error), flush=True)
    if rates:
        print(f"output tokens per second after the first event: median {statistics.median(rates):.0f}, range {min(rates):.0f} to {max(rates):.0f}")

    print("\n## D. A small coding task, then the code is run", flush=True)
    task = ("Write a Python 3 module with one function merge_intervals(intervals: list[tuple[int, int]]) -> list[tuple[int, int]] that merges "
            "overlapping or touching closed integer intervals and returns them sorted. Then add plain assert-based tests under "
            "if __name__ == '__main__': covering empty input, touching intervals such as (1, 2) and (3, 4), nested intervals, unsorted input "
            "and negative numbers, and print 'ALL TESTS PASSED' at the end. Standard library only. Reply with one fenced python block and nothing else.")
    for effort in ("low", "high"):
        try:
            r = ask(task, effort=effort)
            line(f"effort {effort}", r)
            found = re.search(r"```(?:python)?\n(.*?)```", r["text"], re.S)
            if not found:
                print("  no fenced code block in the reply")
                continue
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "merge_intervals.py"
                path.write_text(found.group(1))
                run = subprocess.run([sys.executable, "-I", str(path)], capture_output=True, text=True, timeout=20, env={}, cwd=folder)
            print(f"  {len(found.group(1).splitlines())} lines of code; exit code {run.returncode}; last output line: {(run.stdout.strip().splitlines() or ['(none)'])[-1][:120]}"
                  + (f"; error: {run.stderr.strip().splitlines()[-1][:200]}" if run.returncode else ""))
        except Exception as error:
            print(f"effort {effort}:", problem(error), flush=True)

    print("\n## E. Tool use", flush=True)
    tools = [{"toolSpec": {"name": "get_order_status", "description": "Looks up the status of a customer order by its order number.",
                           "inputSchema": {"json": {"type": "object", "properties": {"order_number": {"type": "string", "description": "For example ORD-12345"},
                                                                                     "include_history": {"type": "boolean"}},
                                                    "required": ["order_number"]}}}}]
    for prompt in ("Where is my order ORD-48213? I would like the full history as well.", "What is the capital of Ireland?"):
        try:
            r = ask(prompt, effort="low", tools=tools, system="You are a support assistant. Use tools only when they are needed.")
            line("tool request" if r["tool"] else "no tool", r)
            print(f"  asked: {prompt} | tool called: {r['tool']} | input: {r['tool_input'][:200]} | text: {r['text'].strip()[:120]}")
        except Exception as error:
            print("tool use:", problem(error), flush=True)

    cost = (spent["in"] * PRICE_IN + spent["out"] * PRICE_OUT) / 1e6
    print(f"\ntotal: {spent['calls']} requests, {spent['in']} input tokens, {spent['out']} output tokens, about ${cost:.4f} at $1 and $3 per million")


if __name__ == "__main__":
    main()
