"""Explicit owner-run evaluation. Retain no paths, clips, features or model after exit."""

import json
import sys
from pathlib import Path

from ada.wake_fit import compare


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--enroll":
        return 2
    try:
        root = Path(sys.argv[2])
        if (
            not root.is_absolute()
            or str(root).startswith(("//", "\\\\"))
            or root.resolve().is_relative_to(Path(__file__).resolve().parents[1])
        ):
            return 2
        manifest = root / "enrollment.json"
        if manifest.is_symlink() or manifest.stat().st_size > 131072:
            return 2
        print(json.dumps(compare(root, json.loads(manifest.read_bytes()))))
        return 0
    except Exception:
        print("Check consent, clip format and independent sessions. No detector retained.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
