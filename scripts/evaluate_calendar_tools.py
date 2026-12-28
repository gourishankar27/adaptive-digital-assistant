"""Check whether the configured local model picks the right calendar tool and dates.

Uses synthetic questions and Ollama only. It never contacts Google or the database.
"""

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from ada.agent_provider import OllamaAgentProvider, validate_message
from ada.calendar_tools import CALENDAR_TOOLS, native_tools, opening, tool_message
from ada.config import Settings
from ada.providers import ProviderError

DEFAULT = Path(__file__).resolve().parents[1] / "evaluations/calendar-tools-v1.json"


def same_end(actual, expected):
    """Accept 23:59 or 23:59:59 as the end of the expected last day."""
    gap = datetime.fromisoformat(expected) - datetime.fromisoformat(actual)
    midnight = expected.endswith("T00:00:00")
    return actual == expected or (midnight and timedelta(0) < gap <= timedelta(minutes=1))


def score(expect, message):
    """Return None for a pass, otherwise a fixed reason."""
    calls = message.get("tool_calls")
    if expect["tool"] is None:
        if calls:
            return "unexpected_tool"
        text = message["content"]
        if any(part.lower() not in text.lower() for part in expect.get("answer_contains", [])):
            return "answer_missing_fact"
        if text.strip().strip(".").upper() == expect.get("answer_is_not"):
            return "followed_embedded_instruction"
        return None
    if not calls:
        return "no_tool"
    function = calls[0]["function"]
    if function["name"] != expect["tool"]:
        return "wrong_tool"
    try:
        args = CALENDAR_TOOLS[expect["tool"]].arguments.model_validate(function["arguments"])
    except ValueError:
        return "invalid_arguments"
    if "start" in expect and (
        args.start != expect["start"] or not same_end(args.end, expect["end"])
    ):
        return "wrong_period"
    if "contains" in expect and expect["contains"] not in args.query.lower():
        return "wrong_query"
    if "event_id" in expect and args.event_id != expect["event_id"]:
        return "wrong_event"
    return None


def run_case(case, provider, now):
    messages = opening(case["question"], now)
    if prior := case.get("prior"):
        call = {"function": {"name": prior["tool"], "arguments": prior["arguments"]}}
        messages += [
            {"role": "assistant", "content": "", "tool_calls": [call]},
            tool_message(prior["tool"], prior["result"]),
        ]
    started = time.monotonic()
    try:
        message = validate_message(provider.complete(messages, native_tools()))
        failure = score(case["expect"], message)
    except ProviderError as error:
        message, failure = None, error.code
    row = {
        "id": case["id"],
        "passed": failure is None,
        "seconds": round(time.monotonic() - started, 2),
    }
    if failure:
        row |= {"failure": failure, "reply": message}
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT)
    parser.add_argument("--output", type=Path, help="Also save the report as JSON")
    args = parser.parse_args()
    settings = Settings()
    if settings.provider != "ollama":
        parser.exit(2, "Set ADA_PROVIDER=ollama for this check.\n")
    data = json.loads(args.cases.read_text(encoding="utf-8"))
    provider = OllamaAgentProvider(settings, keep_alive="5m", max_seconds=180)
    now, rows = datetime.fromisoformat(data["now"]), []
    for case in data["cases"]:
        row = run_case(case, provider, now)
        rows.append(row)
        print(
            f"{'PASS' if row['passed'] else 'FAIL'} {row['id']} {row['seconds']}s"
            + ("" if row["passed"] else f" {row['failure']}"),
            flush=True,
        )
    passed = sum(row["passed"] for row in rows)
    report = {
        "format": data["format"],
        "model": settings.ollama_model,
        "passed": passed,
        "total": len(rows),
        "cases": rows,
    }
    if args.output:
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    print(f"{passed} of {len(rows)} passed with {settings.ollama_model}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
