"""Manual local demo; live Geoclient calls are never part of pytest."""

import argparse
import json

from .resolver import get_property_context


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve an NYC address and look up local LPC context.")
    parser.add_argument("address", nargs="?", default="420 West 45th St, New York, NY")
    args = parser.parse_args()
    result = get_property_context(args.address)
    print(json.dumps(result.model_dump(exclude={"matching_records"}), indent=2))


if __name__ == "__main__":
    main()
