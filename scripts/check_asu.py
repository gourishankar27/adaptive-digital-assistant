"""Check the ASU gateway without an ADA login, running server, database or GPU."""

import argparse
import sys
from statistics import median
from threading import Event
from time import monotonic

from ada.asu import AsuAgent, AsuExtractor, AsuProvider, AsuVision
from ada.config import Settings
from ada.extraction import ExtractionResult, extraction_messages
from ada.providers import Completion, ProviderError


def check(settings, live=False, vision_cases=False, transport=None):
    chat = AsuProvider(settings, transport)
    if not chat.available(check_vision=vision_cases):
        print("A required ASU model or capability was missing.")
        return 1
    print(f"ASU available. Chat {chat.model}, tools {settings.asu_tool_model}.")
    viewer = AsuVision(settings, transport)
    if settings.one_shot or vision_cases:
        print(f"Vision {viewer.model}, reasoning {viewer.effort}.")
    if live:
        messages = [
            {"role": "system", "content": "The invented count is 32."},
            {"role": "user", "content": "What is the count? Reply with just the two digits."},
        ]
        parts = list(chat.stream(messages, Event()))
        if (
            not parts
            or not isinstance(parts[-1], Completion)
            or parts[-1].text != "32"
            or "".join(parts[:-1]).strip() != "32"
        ):
            raise ValueError("stream")
        print("Context and streaming passed.")
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "calculator",
                    "description": "Evaluate a simple arithmetic expression",
                    "parameters": {
                        "type": "object",
                        "properties": {"expression": {"type": "string"}},
                        "required": ["expression"],
                    },
                },
            }
        ]
        proposal = AsuAgent(settings, transport).complete(
            [{"role": "user", "content": "Call calculator with expression 4+5."}], tools
        )
        fn = proposal["tool_calls"][0]["function"]
        if fn["name"] != "calculator" or fn["arguments"]["expression"].replace(" ", "") != "4+5":
            raise ValueError("tool")
        print("Native tool proposal passed. No tool executed.")
        extractor = AsuExtractor(settings, transport)
        result = extractor.complete(extraction_messages([], extractor.extraction_prompt))
        if ExtractionResult.model_validate_json(result.text).candidates:
            raise ValueError("extraction")
        print("Structured extraction passed.")
        if settings.one_shot:
            from ada.asu import encode_rgb

            picture = encode_rgb(64, 64, bytes((0, 0, 255)) * 4096)
            reply = viewer.describe(
                picture, "Which single color fills this square? Answer in one word.", Event()
            )
            if reply.strip(". ").lower() != "blue":
                raise ValueError("vision")
            print("Synthetic native vision passed.")
    if vision_cases:
        from scripts.compare_local import vision
        from scripts.vision_cases import cases

        all_correct = True
        for label, samples in (("Digit cards", vision({"vision"})), ("Scenes", cases())):
            passed = incomplete = 0
            times = []
            for case in samples:
                row = case.messages[0]
                started = monotonic()
                try:
                    answer = viewer.describe(row["images"][0], row["content"], Event())
                except ProviderError as exc:
                    if exc.code not in ("provider_timeout", "response_truncated"):
                        raise
                    incomplete += 1
                else:
                    passed += int(case.matches(answer))
                times.append(monotonic() - started)
            print(
                f"{label} exact matches {passed}/{len(times)}, {incomplete} incomplete. "
                f"Median {median(times):.2f}s, max {max(times):.2f}s."
            )
            all_correct &= passed == len(times)
        return 0 if all_correct else 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Send synthetic chat, tool, schema and optionally image checks.",
    )
    parser.add_argument(
        "--vision-cases",
        action="store_true",
        help="Send the 44 synthetic vision examples for exact scoring.",
    )
    args = parser.parse_args()
    try:
        settings = Settings()
        if settings.provider != "asu":
            parser.exit(2, "Select ADA_PROVIDER=asu for this check.\n")
        return check(settings, args.live, args.vision_cases)
    except ProviderError as exc:
        print(f"ASU check failed ({exc.code}).", file=sys.stderr)
    except Exception:
        print(
            "Check the ASU settings and the last completed check. Private details suppressed.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    sys.exit(main())
