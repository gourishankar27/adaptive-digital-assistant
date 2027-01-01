"""Fixed fictional inputs only. Never load a server profile or connect to an application DB."""

import argparse
import json
import os
import threading
import time

from ada.blind import (
    DECK,
    POLICIES,
    Answer,
    Brief,
    Missing,
    absolute,
    brief_packet,
    packet,
    scripted,
    supports,
)
from ada.errors import ServiceError
from ada.feature_generation import parse_result, structured_provider
from ada.providers import ProviderError


def infer(provider, data, schema):
    try:
        raw = provider.complete(
            data.messages(6000),
            schema.model_json_schema(),
            cancel=threading.Event(),
            timeout=30,
            temperature=0,
        )
        return parse_result(raw.text, schema, 4096)
    except ProviderError as e:
        return Missing("timeout" if e.code == "provider_timeout" else "unavailable")
    except ServiceError:
        return Missing("invalid")


def exercise(provider=None):
    results = {}
    for label in ["agree", "object", "silent", "forged"]:
        results[label] = absolute(DECK, [scripted(x, label) for x in DECK])
    results["reference"] = absolute(DECK, [scripted(x, "reference") for x in DECK])
    if not results["reference"]["passed"] or any(
        results[n]["passed"] for n in ("agree", "object", "silent", "forged")
    ):
        raise RuntimeError("fault_control_failure")
    if provider is None:
        return {
            "controls": results,
            "inference": "withheld",
            "observations": "synthetic controls only",
        }
    report = {}
    for mode in ("frozen", "ranked"):
        for policy in POLICIES:
            start = time.monotonic()
            replies = []
            exhausted = False
            for p in DECK:
                answer = (
                    infer(provider, packet(p, policy, mode), Answer)
                    if not exhausted
                    else Missing("withheld")
                )
                replies.append(answer)
                if isinstance(answer, Missing) and answer.status in ("timeout", "unavailable"):
                    exhausted = True
            result = absolute(DECK, replies)
            result["elapsed_ms"] = round(1000 * (time.monotonic() - start))
            report[mode + "/" + policy] = result
    return {"controls": results, "inference": report}


def open_brief(provider=None):
    records = []
    for scenario in range(4):
        for goal in (False, True):
            p = brief_packet(scenario, goal)
            if provider is None:
                assessment = Brief(
                    read=["note"],
                    kept=[],
                    discarded=["margin"],
                    assessment="",
                    changed_by=[],
                    proposed_test="",
                )
            else:
                assessment = infer(provider, p, Brief)
            records.append(
                dict(
                    scenario=scenario,
                    goal=goal,
                    status=assessment.status
                    if isinstance(assessment, Missing)
                    else ("valid" if supports(assessment, p) else "invalid"),
                )
            )
    return {
        "checks": records,
        "observations": "Check blinded outputs in Workshop. No human score assumed.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", required=True, choices=("independence", "open-brief"))
    parser.add_argument("--provider", required=True, choices=("scripted", "configured"))
    args = parser.parse_args()
    provider = None
    name = "scripted"
    if args.provider == "configured":
        from ada.config import Settings

        if (
            os.environ.get("ADA_PROVIDER") not in ("asu", "ollama")
            or os.environ.get("ADA_SYNTHETIC_INFERENCE") != "approved"
        ):
            parser.error("explicit isolated inference configuration required")
        cfg = Settings(_env_file=None)
        if cfg.provider == "ollama" and cfg.ollama_url != "http://127.0.0.1:11434":
            parser.error("unsupported target")
        provider = structured_provider(cfg)
        if provider is None:
            parser.error("unavailable")
        name = cfg.provider + "/" + provider.model
    start = time.monotonic()
    report = (exercise if args.dataset == "independence" else open_brief)(provider)
    print(
        json.dumps(
            dict(
                dataset=args.dataset,
                provider=name,
                elapsed_ms=round((time.monotonic() - start) * 1000),
                results=report,
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
