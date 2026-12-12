#!/usr/bin/env python3
"""Report papers that are on ORCID but not on the site, and preprints that got published.

    python scripts/check_orcid.py            # prints a Markdown report (empty if all is in sync)

Run weekly by .github/workflows/check-publications.yml, which turns the report into a
GitHub issue so you get an email. To act on it, use the "Add publication" workflow or
scripts/add_publication.py with the DOI.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import add_publication as ap  # noqa: E402

# DOIs on ORCID that should never be suggested (e.g. corrections, duplicates). Lowercase.
IGNORE = set()


def orcid_dois(orcid):
    data = ap.fetch_json(f"https://pub.orcid.org/v3.0/{orcid}/works")
    out = {}
    for g in data.get("group", []):
        for s in g.get("work-summary", []):
            title = ((s.get("title") or {}).get("title") or {}).get("value", "")
            for e in (s.get("external-ids") or {}).get("external-id", []):
                if e.get("external-id-type") == "doi":
                    out[ap.clean_doi(e["external-id-value"])] = title
    return out


def main():
    cfg = ap.config()
    entries = ap.load_entries()
    known = set()
    titles = []
    for _, fm, _ in entries:
        for k in ("doi", "preprint_doi"):
            if fm.get(k):
                known.add(ap.clean_doi(fm[k]))
        titles.append(ap.norm_title(fm.get("title", "")))

    missing = []
    for doi, title in sorted(orcid_dois(cfg["self_orcid"]).items()):
        if doi in known or doi in IGNORE:
            continue
        nt = ap.norm_title(title)
        if any(ap.difflib.SequenceMatcher(None, nt, t).ratio() > 0.9 for t in titles):
            continue  # same paper under another DOI (preprint vs. journal); handled below
        missing.append((doi, title))

    published = []
    for f, fm, _ in entries:
        if fm.get("doi") or not fm.get("preprint_doi"):
            continue
        try:
            rel = ap.crossref(fm["preprint_doi"]).get("relation", {}).get("is-preprint-of", [])
        except Exception:
            continue
        if rel:
            published.append((f.stem, fm["title"], rel[0]["id"]))

    if not missing and not published:
        return
    lines = []
    if missing:
        lines.append("### On ORCID but not on the website\n")
        lines += [f"- [ ] `{d}`: {t}" for d, t in missing]
        lines.append("")
    if published:
        lines.append("### Preprints that are now published\n")
        lines += [f"- [ ] `{j}`: {t} (`{s}`)" for s, t, j in published]
        lines.append("")
    lines.append("To add one: **Actions → Add publication → Run workflow** and paste the DOI, "
                 "or upload a figure named after the DOI (`/` → `_`) to the `_inbox/` folder. "
                 "Running it with the journal DOI updates the existing preprint entry.")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
