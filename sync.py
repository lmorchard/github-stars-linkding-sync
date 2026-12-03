"""CLI for GitHub Stars -> Linkding sync.

Commands:
    python3 sync.py fetch [--out stars.json] [--max-pages N]
    python3 sync.py plan  [--in stars.json]  [--show N]
    python3 sync.py emit  [--in stars.json]  [--out github-stars-import.html]
    python3 sync.py apply [--in stars.json]  [--apply] [--max-creates N]

Two write paths:
    emit  -> Netscape HTML for Linkding UI importer (safe for hundreds of backlog stars)
    apply -> REST API, throttled and capped, for incremental discovery of new stars
"""

import argparse
import json
import os
import sys
import time

import emit as emitmod
import github
import linkding
import plan as planmod

# Load local .env if present. Authoritative over inherited process env.
ENV_PATH = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(ENV_PATH):
    with open(ENV_PATH) as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ[k.strip()] = v.strip()


def cmd_fetch(args):
    """Fetch starred repositories with starred_at timestamps from GitHub."""
    gh_client = github.Client(token=args.github_token, base_url=args.github_api_base)
    print("Fetching starred repos from GitHub...", file=sys.stderr)

    stars = []
    for repo in gh_client.fetch_starred_repos(
        max_pages=args.max_pages,
        per_page=args.per_page,
        stop_url=args.stop_url,
    ):
        stars.append(repo)
        if len(stars) % 100 == 0:
            print(f"  fetched {len(stars)} stars...", file=sys.stderr)

    print(f"Total fetched: {len(stars)} stars", file=sys.stderr)
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(stars, fh, indent=2)

    print(f"Wrote {args.out}")
    return 0


def cmd_plan(args):
    """Read stars.json, check against Linkding, and preview diff."""
    with open(args.input, encoding="utf-8") as fh:
        stars = json.load(fh)

    print(f"Loaded {len(stars)} stars from {args.input}", file=sys.stderr)
    client = linkding.Client(base_url=args.linkding_url, token=args.linkding_token)

    # Use bulk prefetch when scanning more than 20 items to avoid hundreds of serial queries
    use_prefetch = not args.check_limit or args.check_limit > 20
    plan = planmod.build_plan(
        stars,
        client,
        check_limit=args.check_limit,
        bulk_prefetch=use_prefetch,
    )
    summary = planmod.summarize_plan(plan)

    sample_creates = plan["create"][: args.show] if args.show else []
    for item in sample_creates:
        stamp = (item.get("starred_at") or "undated")[:10]
        print(f"+ {stamp} {item['title'][:50]:50} {item['url']}")
        print(f"    tags: {' '.join(item['tags'])}")

    sample_updates = plan["update"][: args.show] if args.show else []
    for item in sample_updates:
        changes = []
        if item["added_tags"]:
            changes.append("+" + " +".join(item["added_tags"]))
        if item.get("description"):
            changes.append("+description")
        print(f"~ {item['title'][:50]:50} {' '.join(changes)}")

    print(json.dumps(summary, indent=2))
    return 0


def cmd_emit(args):
    """Write Netscape HTML for Linkding bulk importer."""
    with open(args.input, encoding="utf-8") as fh:
        stars = json.load(fh)

    client = linkding.Client(base_url=args.linkding_url, token=args.linkding_token)
    use_prefetch = not args.check_limit or args.check_limit > 20
    plan = planmod.build_plan(
        stars,
        client,
        check_limit=args.check_limit,
        bulk_prefetch=use_prefetch,
    )

    # Exclude URLs already in Linkding so existing bookmarks' date_added is preserved
    existing_urls = {item["url"] for item in plan["update"]} | {
        item["url"] for item in plan["unchanged"]
    }

    result = emitmod.write_netscape_html(
        args.out,
        plan["create"],
        folder_name=args.folder_name,
        exclude_urls=existing_urls,
    )

    print(
        f"Wrote {args.out} ({result['bytes']} bytes, {result['emitted']} bookmarks)",
        file=sys.stderr,
    )
    print(
        f"Excluded {len(existing_urls)} URL(s) already in Linkding.",
        file=sys.stderr,
    )
    print(
        "\nNext steps:\n"
        "1. Open Linkding -> Settings -> Import\n"
        f"2. Upload {args.out}\n"
        "3. Once imported, run `apply` for ongoing sync.",
        file=sys.stderr,
    )
    return 0


def cmd_apply(args):
    """Execute incremental writes via Linkding REST API."""
    if not args.apply:
        raise SystemExit("Refusing to write without --apply. Use `plan` to preview.")

    with open(args.input, encoding="utf-8") as fh:
        stars = json.load(fh)

    client = linkding.Client(base_url=args.linkding_url, token=args.linkding_token)
    plan = planmod.build_plan(
        stars,
        client,
        check_limit=args.check_limit,
    )

    pending_creates = len(plan["create"])
    if args.max_creates and pending_creates > args.max_creates:
        raise SystemExit(
            f"Refusing to create {pending_creates} bookmarks via the API in one pass "
            f"(--max-creates is {args.max_creates}).\n\n"
            f"For bulk backlog creation, generate an import file instead:\n"
            f"    python3 sync.py emit --in {args.input}\n"
            "and import it via Linkding's UI (Settings -> Import)."
        )

    created = updated = 0
    shared = args.shared or (os.environ.get("LINKDING_SHARED", "").lower() == "true")
    unread = args.unread or (os.environ.get("LINKDING_UNREAD", "").lower() == "true")

    for item in plan["create"]:
        client.create(
            url=item["url"],
            title=item["title"],
            tags=item["tags"],
            description=item.get("description") or "",
            notes=item.get("notes") or "",
            date_added=item.get("starred_at"),
            shared=shared,
            unread=unread,
        )
        created += 1
        stamp = (item.get("starred_at") or "")[:10]
        print(f"+ {stamp} {item['title'][:60]}", file=sys.stderr)
        time.sleep(args.throttle)

    for item in plan["update"]:
        fields = {}
        if item.get("added_tags"):
            fields["tag_names"] = item["tags"]
        if item.get("description"):
            fields["description"] = item["description"]
        if item.get("notes"):
            fields["notes"] = item["notes"]
        if not fields:
            continue

        client.patch(item["id"], **fields)
        updated += 1
        changes = " +".join(item["added_tags"]) if item.get("added_tags") else ""
        if item.get("description"):
            changes = (changes + " +desc").strip()
        print(f"~ {changes:24} {item['title'][:52]}", file=sys.stderr)
        time.sleep(args.throttle)

    print(
        f"Complete: created {created}, updated {updated}, unchanged {len(plan['unchanged'])}"
    )
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    # fetch
    f = sub.add_parser("fetch", help="fetch starred repos from GitHub")
    f.add_argument("--out", default="stars.json")
    f.add_argument("--max-pages", type=int, default=None)
    f.add_argument("--per-page", type=int, default=100)
    f.add_argument("--stop-url", default=None, help="stop pagination at this repo URL")
    f.add_argument("--github-token", default=os.environ.get("GITHUB_TOKEN"))
    f.add_argument("--github-api-base", default=os.environ.get("GITHUB_API_BASE"))
    f.set_defaults(func=cmd_fetch)

    # plan
    pl = sub.add_parser("plan", help="dry-run diff against Linkding")
    pl.add_argument("--in", dest="input", default="stars.json")
    pl.add_argument("--show", type=int, default=5)
    pl.add_argument("--check-limit", type=int, default=None)
    pl.add_argument("--linkding-url", default=os.environ.get("LINKDING_URL"))
    pl.add_argument("--linkding-token", default=os.environ.get("LINKDING_TOKEN"))
    pl.set_defaults(func=cmd_plan)

    # emit
    em = sub.add_parser("emit", help="write Netscape HTML for bulk import")
    em.add_argument("--in", dest="input", default="stars.json")
    em.add_argument("--out", default="github-stars-import.html")
    em.add_argument("--folder-name", default="GitHub Stars")
    em.add_argument("--check-limit", type=int, default=None)
    em.add_argument("--linkding-url", default=os.environ.get("LINKDING_URL"))
    em.add_argument("--linkding-token", default=os.environ.get("LINKDING_TOKEN"))
    em.set_defaults(func=cmd_emit)

    # apply
    ap = sub.add_parser("apply", help="execute incremental writes (requires --apply)")
    ap.add_argument("--in", dest="input", default="stars.json")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--check-limit", type=int, default=None)
    ap.add_argument("--max-creates", type=int, default=25)
    ap.add_argument("--throttle", type=float, default=0.5)
    ap.add_argument("--shared", action="store_true", default=False)
    ap.add_argument("--unread", action="store_true", default=False)
    ap.add_argument("--linkding-url", default=os.environ.get("LINKDING_URL"))
    ap.add_argument("--linkding-token", default=os.environ.get("LINKDING_TOKEN"))
    ap.set_defaults(func=cmd_apply)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
