#!/usr/bin/env python3
"""Retired self-hosted release packager.

BlockHost is operated as one hosted platform. Personal/Reseller software
archives are no longer built or offered. Keep this command so old automation
fails with an explicit migration message instead of silently producing an
obsolete software package.
"""


def main() -> None:
    raise SystemExit(
        "Self-hosted BlockHost software releases are retired. "
        "Deploy the hosted platform using the internal operator workflows."
    )


if __name__ == "__main__":
    main()
