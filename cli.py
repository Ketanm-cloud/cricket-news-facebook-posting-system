import argparse
import sys
from getpass import getpass

import core


def connect():
    print("See 'Connect your Page' in README.md for where to find these.\n")
    app_id = input("App ID: ").strip()
    secret = getpass("App secret (hidden): ").strip()
    short = getpass("User access token (hidden): ").strip()
    pages = core.find_pages(app_id, secret, short)
    for n, page in enumerate(pages, 1):
        print(f"  {n}. {page['name']}")
    pick = input(f"Which Page? [1-{len(pages)}]: ").strip() or "1"
    if not pick.isdigit() or not 1 <= int(pick) <= len(pages):
        raise core.PostError("That isn't one of the numbers listed.")
    page = pages[int(pick) - 1]
    core.save_env(FB_PAGE_ID=page["id"], FB_PAGE_TOKEN=page["access_token"])
    print(f"Connected to {page['name']}. Now run: python app.py")


def main():
    parser = argparse.ArgumentParser(description="Cricket news to Facebook")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("connect", help="connect your Facebook Page")
    sub.add_parser("fetch", help="collect news as drafts")
    a = sub.add_parser("auto", help="collect news and post it WITHOUT review")
    a.add_argument("--limit", type=int, default=1, help="most posts per run (default 1)")
    args = parser.parse_args()
    errors = []
    try:
        if args.cmd == "connect":
            connect()
        elif args.cmd == "fetch":
            added, errors = core.fetch_news()
            print(f"{added} new drafts")
        else:
            sent, errors = core.auto(max(args.limit, 0))
            print(f"{sent} posted")
    except core.PostError as e:
        errors = [str(e)]
    for e in errors:
        print("Problem:", e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
