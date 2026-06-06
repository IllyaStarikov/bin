#!/usr/bin/env python3
"""Unfollow every podcast in your Pocket Casts account, to start fresh.

Pocket Casts has no built-in "remove all" button, so this script logs into the
unofficial Pocket Casts JSON API, lists your subscriptions, and unfollows each
one. It is intentionally cautious: it shows you what it will do, and a real run
must be confirmed by typing the exact subscription count.

The API used here is unofficial (reverse-engineered from the web player) and may
change or break without notice. Use at your own risk.

Usage:
    # Show what would be removed, change nothing:
    python3 pocketcasts_reset.py --dry-run

    # Actually unfollow everything (prompts for confirmation):
    python3 pocketcasts_reset.py

Credentials are read from the environment, or prompted for interactively:
    POCKETCASTS_EMAIL
    POCKETCASTS_PASSWORD

No credentials or tokens are ever written to disk or logged.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request

API_BASE = "https://api.pocketcasts.com"
LOGIN_URL = f"{API_BASE}/user/login"
LIST_URL = f"{API_BASE}/user/podcast/list"
UNSUBSCRIBE_URL = f"{API_BASE}/user/podcast/unsubscribe"

# A real-looking User-Agent; some endpoints reject the default urllib agent.
USER_AGENT = "pocketcasts-reset/1.0 (+https://github.com/IllyaStarikov/bin)"


class PocketCastsError(Exception):
    """Raised when the Pocket Casts API returns an error or unexpected data."""


def _post(url: str, payload: dict, token: str | None = None) -> dict:
    """POST JSON to the Pocket Casts API and return the decoded JSON response."""
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body.strip() else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace").strip()
        raise PocketCastsError(
            f"{url} returned HTTP {error.code} {error.reason}" + (f": {detail}" if detail else "")
        ) from error
    except urllib.error.URLError as error:
        raise PocketCastsError(f"Could not reach {url}: {error.reason}") from error


def login(email: str, password: str) -> str:
    """Authenticate and return a bearer token."""
    payload = {"email": email, "password": password, "scope": "webplayer"}
    data = _post(LOGIN_URL, payload)
    token = data.get("token") or data.get("accessToken")
    if not token:
        raise PocketCastsError(
            "Login succeeded but no token was returned. Check your email/password."
        )
    return token


def list_podcasts(token: str) -> list[dict]:
    """Return the list of subscribed podcasts (each has 'uuid' and 'title')."""
    data = _post(LIST_URL, {"v": "1"}, token=token)
    podcasts = data.get("podcasts")
    if podcasts is None:
        raise PocketCastsError("Unexpected response: no 'podcasts' field in list.")
    return podcasts


def unsubscribe(token: str, uuid: str) -> None:
    """Unfollow a single podcast by its uuid."""
    _post(UNSUBSCRIBE_URL, {"uuid": uuid}, token=token)


def get_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """Resolve credentials from CLI flags, environment, then interactive prompt."""
    email = args.email or os.environ.get("POCKETCASTS_EMAIL")
    password = os.environ.get("POCKETCASTS_PASSWORD")
    if not email:
        email = input("Pocket Casts email: ").strip()
    if not password:
        password = getpass.getpass("Pocket Casts password: ")
    if not email or not password:
        raise PocketCastsError("Email and password are both required.")
    return email, password


def confirm(count: int) -> bool:
    """Require the user to type the exact count to proceed with a real run."""
    print(
        f"\nThis will unfollow ALL {count} podcasts. This cannot be undone in bulk\n"
        f"(you can re-add podcasts individually later)."
    )
    answer = input(f'Type "{count}" to confirm, or anything else to cancel: ').strip()
    return answer == str(count)


def run(args: argparse.Namespace) -> int:
    """Execute the reset flow. Returns a process exit code."""
    email, password = get_credentials(args)

    print("Logging in...")
    token = login(email, password)

    podcasts = list_podcasts(token)
    count = len(podcasts)
    if count == 0:
        print("No subscriptions found. Nothing to do.")
        return 0

    print(f"\nFound {count} subscribed podcast(s):")
    for podcast in podcasts:
        print(f"  - {podcast.get('title', podcast.get('uuid', '<unknown>'))}")

    if args.dry_run:
        print(f"\nDry run: would unfollow {count} podcast(s). Nothing was changed.")
        return 0

    if not args.yes and not confirm(count):
        print("Cancelled. Nothing was changed.")
        return 1

    print()
    failures: list[tuple[str, str]] = []
    for index, podcast in enumerate(podcasts, start=1):
        uuid = podcast.get("uuid")
        title = podcast.get("title", uuid or "<unknown>")
        if not uuid:
            failures.append((title, "missing uuid"))
            continue
        try:
            unsubscribe(token, uuid)
            print(f"  [{index}/{count}] Unfollowed: {title}")
        except PocketCastsError as error:
            failures.append((title, str(error)))
            print(f"  [{index}/{count}] FAILED:     {title} ({error})")
        if args.delay > 0 and index < count:
            time.sleep(args.delay)

    succeeded = count - len(failures)
    print(f"\nDone. Unfollowed {succeeded}/{count} podcast(s).")
    if failures:
        print(f"{len(failures)} failed:")
        for title, reason in failures:
            print(f"  - {title}: {reason}")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Unfollow every podcast in your Pocket Casts account."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List what would be unfollowed and exit without changing anything.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Skip the interactive confirmation prompt (for automation).",
    )
    parser.add_argument(
        "--email",
        help="Account email (else POCKETCASTS_EMAIL env var, else prompt).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.3,
        help="Seconds to wait between unsubscribe calls (default: 0.3).",
    )
    args = parser.parse_args(argv)

    try:
        return run(args)
    except PocketCastsError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
