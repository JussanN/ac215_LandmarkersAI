"""List partially and fully untested functions from this run's coverage JSON."""

import json
from pathlib import Path
import sys


def main():
    report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print("# Backend functions with missed lines\n")
    for path, measurement in sorted(report["files"].items()):
        if not measurement["missing_lines"]:
            continue
        print(f"\n## {path}\n")
        for name, function in measurement["functions"].items():
            missing = function["missing_lines"]
            if missing:
                location = ", ".join(str(line) for line in missing)
                scope = name or "module scope"
                print(f"- `{scope}` missed lines {location}")


if __name__ == "__main__":
    main()
