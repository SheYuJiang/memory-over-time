#!/usr/bin/env python3
"""fact_card.py: generate a "what is true now" note from the fact log, with an expiry date.

Why: a hand-written note "Anna is in Porto" is right for a week and then lies for months, because
nobody comes back to edit it. Here the note is generated, and it says until when to trust it:
  known       the fact has a known end, the note is valid until then
  rolling     no known end: valid until tomorrow. If the generator dies, the note expires by itself
  stale       no news for --stale-days (14): the last known value, marked as unreliable

  python3 tools/fact_card.py --root DIR --subject Anna --attribute location --out NOTE.md [--apply]

Run it daily. Without --apply it prints the note. It refuses to touch a file that it did not
generate or that was edited by hand, and keeps the previous version in NOTE.md.bak.
What it does not do: it does not know the truth, only the log. Exit 0 = done, 1 = refused or no
live fact (the old note is left as it is), 2 = bad call.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "code"))
from fact_history import Store, _live_at, _parse  # noqa: E402


def current(store, subject, attribute, now):
    """(live fact, last time it was confirmed) or (None, None). A repeat of the same value counts as news."""
    chain = [f for f in store.chain(subject, attribute) if f["expired_at"] is None and _parse(f["valid_at"]) <= now]
    live = [f for f in chain if _live_at(f, now)]
    if not live:
        return None, None
    fact, first = live[-1], live[-1]
    for f in reversed(chain[:chain.index(fact)]):
        gap = f["invalid_at"] is None or _parse(f["invalid_at"]) < _parse(first["valid_at"])
        if f["value"] != fact["value"] or gap:      # two separate stays are not one long stay
            break
        first = f
    return dict(fact, since=first["valid_at"]), _parse(fact["valid_at"])


def render(fact, confirmed, now, stale_days):
    """Text of the note. The digest at the end lets the next run see a manual edit."""
    if fact["invalid_at"]:
        kind, to = "known", _parse(fact["invalid_at"]).date()
    elif now - confirmed > datetime.timedelta(days=stale_days):
        kind, to = "stale", (confirmed + datetime.timedelta(days=stale_days)).date()
    else:
        kind, to = "rolling", (now + datetime.timedelta(days=1)).date()
    q = lambda s: json.dumps(str(s), ensure_ascii=False)  # noqa: E731  a JSON string is valid YAML
    said = "Last known, NOT confirmed since %s" % confirmed.date() if kind == "stale" else "Now"
    text = "\n".join(["---", "subject: " + q(fact["subject"]), "attribute: " + q(fact["attribute"]),
                      "value: " + q(fact["value"]), "valid_from: %s" % fact["since"][:10], "valid_to: %s" % to,
                      "valid_to_kind: " + kind, "fact_id: " + q(fact["id"]), "source: " + q(fact.get("source") or "-"),
                      "generated_by: fact_card.py", "---", "",
                      "%s: %s, %s = %s." % (said, fact["subject"], fact["attribute"], " ".join(fact["value"].split())),
                      "Do not edit: add a fact to the log instead.", ""])
    return text + "<!-- digest %s -->\n" % digest(text)


def digest(text):
    """Short hash of the generated part."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def ours(text):
    """Was the file generated here and left untouched?"""
    m = re.search(r"<!-- digest ([0-9a-f]{16}) -->\n\Z", text)
    return bool(m) and digest(text[:m.start()]) == m.group(1)


def main(argv=None, now=None):
    """Command line entry point. `now` is for tests."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("--root", "--subject", "--attribute", "--out"):
        ap.add_argument(name, required=True)
    ap.add_argument("--stale-days", type=int, default=14)
    ap.add_argument("--apply", action="store_true", help="write the note")
    a = ap.parse_args(argv)
    now, store, out = now or datetime.datetime.now(datetime.timezone.utc), Store(Path(a.root)), Path(a.out)
    fact, confirmed = current(store, a.subject, a.attribute, now)
    if store.bad:
        print("warning: %d unreadable lines in the log" % store.bad, file=sys.stderr)
    if not fact:
        print("no live fact for %s.%s, the note is left as it is" % (a.subject, a.attribute), file=sys.stderr)
        return 1
    text = render(fact, confirmed, now, a.stale_days)
    if not a.apply:
        print(text, end="")
        return 0
    old = out.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") if out.exists() else None
    if old is not None and not ours(old):
        print("refused: %s was written or edited by hand" % out.name, file=sys.stderr)
        return 1
    if old != text:
        for path, data in ((Path(str(out) + ".bak"), old), (out, text)):
            if data is not None:
                fd, tmp = tempfile.mkstemp(prefix=".fact-card-", dir=str(path.parent))
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data.encode("utf-8"))
                os.chmod(tmp, 0o644)
                os.replace(tmp, path)
    print("unchanged" if old == text else "written: " + out.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
