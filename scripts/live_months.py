"""Replay only the built-in world. No target option or application configuration."""

import argparse
import json

from ada.live_months import check_faults, run


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--scenario", required=True, choices=("life-v1",))
    cli.add_argument("--seed", type=int, required=True)
    args = cli.parse_args()
    print(json.dumps(dict(report=run(args.seed), faults=check_faults(args.seed)), sort_keys=True))


if __name__ == "__main__":
    main()
