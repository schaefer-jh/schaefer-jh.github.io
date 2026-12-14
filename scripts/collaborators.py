#!/usr/bin/env python3
"""Find the collaborating lab (corresponding author) of each paper.

    python scripts/collaborators.py            # fill in papers that have no `collaborators:` yet
    python scripts/collaborators.py --all      # look again at every paper
    python scripts/collaborators.py --report   # only list what still needs your input (Markdown)

For each paper it reads the corresponding authors from bioRxiv (preprints) and
Europe PMC full text (open-access papers), drops you and your supervisors
(`supervisors` in _config.yml), and stores the rest:

  * in the paper:            collaborators: [Lena Pernas]       (or `false` = none)
  * once per person in _data/collaborators.yml:
        Lena Pernas:
          institution: UCLA            # short name from ROR
          url: https://...             # lab website, from the person's ORCID record

What cannot be found automatically is asked for at the terminal (when run by hand)
or listed in the weekly "New publications" issue (when run on GitHub). To fix or
add something by hand, edit _data/collaborators.yml or the paper's `collaborators:`.
Use `url: ''` for a collaborator without a lab website, so you are not asked again.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata
import urllib.parse
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import add_publication as ap  # noqa: E402

DATA = ap.ROOT / "_data" / "collaborators.yml"
HEADER = ("# Collaborating labs shown on publication entries (see scripts/collaborators.py).\n"
          "# institution: short name; url: lab website ('' = none, don't ask again).\n")


# ---------------------------------------------------------------- sources
def fetch_json(url, tries=2, timeout=20):
    """JSON GET with a short timeout and one retry: ORCID and Europe PMC sometimes hang or answer empty."""
    import json
    import time
    for i in range(tries):
        try:
            return json.loads(fetch_text(url, timeout=timeout, tries=1, accept="application/json")[1])
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3)


def fetch_text(url, timeout=30, tries=2, accept="*/*"):
    import time
    import urllib.request
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ap.UA, "Accept": accept})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.geturl(), r.read(2_000_000).decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3)


def biorxiv_corresponding(doi):
    """[(full name, affiliation)] from the bioRxiv API (one corresponding author)."""
    try:
        d = fetch_json(f"https://api.biorxiv.org/details/biorxiv/{doi}")
    except Exception:
        return []
    for c in reversed(d.get("collection") or []):
        if c.get("author_corresponding"):
            return [(clean_name(c["author_corresponding"]), c.get("author_corresponding_institution") or "")]
    return []


def clean_name(n):
    """'Scott M. Stagg' -> 'Scott Stagg' (drop middle initials)."""
    parts = n.split()
    keep = [p for i, p in enumerate(parts) if i in (0, len(parts) - 1) or len(p.rstrip(".")) > 1]
    return " ".join(keep)


def _text(x):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x)).strip()


def pmc_corresponding(pmcid):
    """[(full name, affiliation, orcid)] from the Europe PMC full-text XML."""
    num = re.sub(r"\D", "", pmcid)
    xml = ""
    for url, t in ((f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={num}", 30),
                   (f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML", 45)):
        try:
            xml = fetch_text(url, timeout=t, tries=1)[1]
        except Exception:
            continue
        if "<contrib" in xml:
            break
    if "<contrib" not in xml:
        return []
    front = xml.split("</front>")[0]
    # Notes that mean "corresponding author" (Nature uses a footnote, others <corresp>).
    corr_ids = set(re.findall(r'<corresp[^>]*id="([^"]+)"', front))
    for fid, body in re.findall(r'<fn[^>]*id="([^"]+)"[^>]*>(.*?)</fn>', front, re.S):
        if re.search(r"correspond", body, re.I):
            corr_ids.add(fid)
    affs = {a: _text(re.sub(r"<label>.*?</label>", "", t, flags=re.S))
            for a, t in re.findall(r'<aff[^>]*id="([^"]+)"[^>]*>(.*?)</aff>', front, re.S)}
    # Some journals only name them in a note: "Corresponding Authors: Jeffery W. Kelly, Martin Gruebele".
    corr_text = _plain(" ".join(_text(m) for m in re.findall(r"<corresp[^>]*>(.*?)</corresp>", front, re.S)))
    contribs = [c for c in re.findall(r"<contrib(?:\s[^>]*)?>.*?</contrib>", front, re.S)
                if not re.search(r'contrib-type="(?!author)', c.split(">")[0])]  # skip editors, reviewers
    marked = any('corresp="yes"' in c.split(">")[0] or corr_ids & set(re.findall(r'rid="([^"]+)"', c))
                 for c in contribs)
    out = []
    for c in contribs:
        rids = re.findall(r'<xref[^>]*rid="([^"]+)"', c)
        rids = [x for r in rids for x in r.split()]
        if marked:
            if 'corresp="yes"' not in c.split(">")[0] and not corr_ids & set(rids):
                continue
        else:
            fam_ = _plain(_text((re.findall(r"<surname>(.*?)</surname>", c, re.S) or [""])[0]))
            if not fam_ or f" {fam_} " not in f" {corr_text} ":
                continue
        given = _text((re.findall(r"<given-names[^>]*>(.*?)</given-names>", c, re.S) or [""])[0])
        fam = _text((re.findall(r"<surname>(.*?)</surname>", c, re.S) or [""])[0])
        orcid = (re.findall(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", c) or [None])[0]
        aff = next((affs[r] for r in rids if r in affs), "")
        if fam:
            out.append((clean_name(f"{given} {fam}"), aff, orcid))
    return out


def ror_short_name(affiliation):
    """'..., University of California Los Angeles, USA' -> 'UCLA' (ROR acronym or name)."""
    if not affiliation:
        return None
    rid = re.search(r"ror\.org/(0[a-z0-9]{8})", affiliation)
    try:
        if rid:  # the journal already tagged the institution
            d = {"items": [{"chosen": True, "organization": fetch_json("https://api.ror.org/v2/organizations/" + rid.group(1))}]}
        else:
            d = fetch_json("https://api.ror.org/v2/organizations?affiliation=" + urllib.parse.quote(affiliation))
    except Exception:
        return None
    def norm(s):
        s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
        return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())
    aff = norm(affiliation)
    best, best_len = None, 0
    for it in d.get("items", []):
        org = it["organization"]
        names = org.get("names", [])
        display = next((n["value"] for n in names if "ror_display" in n["types"]), None)
        acronym = next((n["value"] for n in names if "acronym" in n["types"]), None)
        labels = [n["value"] for n in names if not {"acronym"} & set(n["types"])]
        # Acronym only for long names (UCLA, UCSF); 'UM' or 'FSU' alone would be ambiguous.
        short = acronym if acronym and len(acronym) >= 3 and display and len(display) > 32 else display
        if it.get("chosen"):
            return short
        # Otherwise: the most specific organization whose name appears in the affiliation text.
        for lab in labels:
            n = norm(lab)
            if it.get("score", 0) >= 0.8 and n and n in aff and len(n) > best_len:
                best, best_len = short, len(n)
    return best


def orcid_lab_url(name, orcid=None):
    """Lab website listed on the person's ORCID record (best effort)."""
    try:
        if not orcid:
            given, fam = (_plain(x) for x in name.rsplit(" ", 1))
            q = f'family-name:"{fam}" AND given-names:"{given.split()[0]}"'
            d = fetch_json("https://pub.orcid.org/v3.0/expanded-search/?rows=5&q=" + urllib.parse.quote(q))
            hits = d.get("expanded-result") or []
            if len(hits) != 1:
                return None
            orcid = hits[0]["orcid-id"]
        d = fetch_json(f"https://pub.orcid.org/v3.0/{orcid}/researcher-urls")
    except Exception:
        return None
    urls = [(u.get("url-name") or "", (u.get("url") or {}).get("value", "")) for u in d.get("researcher-url", [])]
    urls = [(n, u) for n, u in urls if u and not re.search(r"twitter|x\.com|linkedin|scholar\.google|researchgate|bsky", u, re.I)]
    for n, u in urls:
        if re.search(r"lab|group|research", n + u, re.I):
            return u
    return urls[0][1] if urls else None


def _plain(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def guessed_lab_url(name, institution=None):
    """Try <surname>lab.com/.org. Accept it only if its title says '<Surname> Lab' and its home,
    team, people or contact page mentions both the first name and the institution
    (frohlichlab.com, for example, is a different Fröhlich and is rejected)."""
    if not institution:
        return None
    fam = name.split()[-1]
    given, surname, inst = _plain(name.split()[0]), _plain(fam), _plain(institution)
    for slug in dict.fromkeys((ap.ascii_slug(fam), surname.replace(" ", ""))):
        for tld in ("com", "org"):
            base = f"https://www.{slug}lab.{tld}"
            try:
                _, home = fetch_text(base + "/", timeout=15, tries=1)
            except Exception:
                continue
            title = _plain(html.unescape((re.findall(r"<title[^>]*>(.*?)</title>", home, re.S | re.I) or [""])[0]))
            if f"{surname} lab" not in title:
                continue
            seen = {"given": False, "inst": False}
            for path in ("", "/team", "/people", "/contact"):
                try:
                    page = home if not path else fetch_text(base + path, timeout=15, tries=1)[1]
                except Exception:
                    continue
                page = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S | re.I)
                text = " " + _plain(html.unescape(re.sub(r"<[^>]+>", " ", page))) + " "
                seen["given"] |= f" {given} " in text
                seen["inst"] |= f" {inst} " in text
                if all(seen.values()):
                    return base + "/"
    return None


def lab_url(name, orcid=None, institution=None):
    return orcid_lab_url(name, orcid) or guessed_lab_url(name, institution)


# ---------------------------------------------------------------- logic
def _fold(s):
    """Surname key that matches 'Fröhlich', 'Froehlich' and 'Frohlich'."""
    s = ap.ascii_slug(s)
    for a, b in (("ae", "a"), ("oe", "o"), ("ue", "u")):
        s = s.replace(a, b)
    return s


def excluded_surnames():
    cfg = ap.config()
    return {_fold(n) for n in cfg.get("self_names", []) + cfg.get("supervisors", [])}


def corresponding_of(fm):
    found = []  # (name, affiliation, orcid)
    if fm.get("pmcid"):
        found += pmc_corresponding(fm["pmcid"])
    if fm.get("preprint_doi"):
        found += [(n, a, None) for n, a in biorxiv_corresponding(fm["preprint_doi"])]
    seen, out = set(), []
    for n, a, o in found:
        k = _fold(n.split()[-1])
        if k not in seen:
            seen.add(k)
            out.append((n, a, o))
    return out


def load_people():
    return yaml.safe_load(DATA.read_text()) or {} if DATA.exists() else {}


def save_people(people):
    DATA.write_text(HEADER + yaml.safe_dump(dict(sorted(people.items())), sort_keys=False,
                                            allow_unicode=True, width=1000))


def needs_details(info):
    return not info or info.get("institution") in (None,) or info.get("url") is None


def update_paper(path, fm, body, people, quiet=False):
    """Fill fm['collaborators'] for one paper. Returns a problem string or None."""
    corr = corresponding_of(fm)
    if not corr:
        return f"`{path.stem}`: corresponding author not found automatically"
    skip = excluded_surnames()
    sur = lambda n: _fold(n.split()[-1])  # noqa: E731
    aff_key = lambda a: _plain(re.sub(r"https?://\S+|grid\.\S+|\b\d{4} \d{4} \d{4} \d{3}[\dX]\b|^[a-z] ", " ", a or ""))  # noqa: E731
    # Someone with exactly a supervisor's affiliation is in that lab (e.g. a staff scientist).
    sup_affs = {aff_key(a) for n, a, _ in corr if sur(n) in skip and a}
    corr = [c for c in corr if sur(c[0]) not in skip and not (c[1] and aff_key(c[1]) in sup_affs)]
    # A first author who is co-corresponding with a senior author at the same address: keep the senior.
    first = sur(re.sub(r"[*#&;0-9]|\*\*", "", (fm.get("authors") or "x").split(",")[0]).strip().rsplit(" ", 1)[0] or "x")
    if len(corr) > 1:
        corr = [c for c in corr if not (sur(c[0]) == first and any(
            o is not c and aff_key(o[1]) == aff_key(c[1]) for o in corr))]
    names = []
    for name, aff, orcid in corr:
        # Reuse an existing person with the same surname + first initial (spelling varies by source).
        key = next((k for k in people if _fold(k.split()[-1]) == _fold(name.split()[-1])
                    and k[0].lower() == name[0].lower()), name)
        info = people.setdefault(key, {"institution": None, "url": None})
        if info.get("institution") is None:
            info["institution"] = ror_short_name(aff)
            if info["institution"] is None and aff:
                info["affiliation_found"] = aff  # shown when asking, so you can shorten it
        if info.get("url") is None:
            info["url"] = lab_url(key, orcid, info.get("institution"))
        names.append(key)
    fm["collaborators"] = names or False
    ap.write_entry(path, fm, body)
    if not quiet:
        print(f"{path.stem}: {', '.join(names) or 'none (you / supervisors only)'}")
    return None


def missing_details(people):
    return {k: v for k, v in people.items() if needs_details(v)}


def ask(people, problems):
    """Interactive fallback: ask for what the lookup could not find."""
    for name, info in missing_details(people).items():
        print(f"\n{name}" + (f"  (affiliation found: {info['affiliation_found']})" if info.get("affiliation_found") else ""))
        if info.get("institution") is None:
            v = input("  Institution, short (Enter to skip): ").strip()
            info["institution"] = v or None
        if info.get("url") is None:
            v = input("  Lab website URL ('-' = none, Enter to skip): ").strip()
            info["url"] = "" if v == "-" else (v or None)
        if not needs_details(info):
            info.pop("affiliation_found", None)
    for p in problems:
        stem = p.split("`")[1]
        v = input(f"\n{stem}: no corresponding author found. Collaborator name(s), comma-separated "
                  "('-' = none, Enter to skip): ").strip()
        if not v:
            continue
        path = ap.PUB_DIR / f"{stem}.md"
        _, fm, body = next(e for e in ap.load_entries() if e[0] == path)
        names = [n.strip() for n in v.split(",") if n.strip() and v != "-"]
        for n in names:
            people.setdefault(n, {"institution": None, "url": None})
        fm["collaborators"] = names or False
        ap.write_entry(path, fm, body)
        if names:
            ask(people, [])


def report(people, problems):
    lines = []
    miss = missing_details(people)
    if miss or problems:
        lines.append("### Collaborating labs that need details\n")
        for name, info in miss.items():
            what = [w for w, k in (("institution", "institution"), ("lab website", "url")) if info.get(k) is None]
            lines.append(f"- [ ] **{name}**: add {' and '.join(what)} in `_data/collaborators.yml`")
        for p in problems:
            lines.append(f"- [ ] {p}: add `collaborators: [Full Name]` (or `false`) to the paper")
        lines.append("")
    return "\n".join(lines)


def _names_in(stems):
    return {n for f, fm, _ in ap.load_entries() if f.stem in stems for n in (fm.get("collaborators") or [])}


def run(only_new=True, interactive=None, quiet=False, stems=None):
    people = load_people()
    problems = []
    for path, fm, body in ap.load_entries():
        if stems and path.stem not in stems:
            continue
        if only_new and "collaborators" in fm:
            continue
        p = update_paper(path, fm, body, people, quiet)
        if p:
            problems.append(p)
    for name, info in people.items():  # retry lab websites that weren't found last time
        if info.get("url") is None and (not stems or name in _names_in(stems)):
            info["url"] = lab_url(name, institution=info.get("institution"))
    if interactive is None:
        interactive = sys.stdin.isatty()
    if interactive and (missing_details(people) or problems):
        ask(people, problems)
        problems = [p for p in problems if "collaborators" not in
                    next(e for e in ap.load_entries() if e[0].stem == p.split("`")[1])[1]]
    save_people(people)
    return people, problems


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--all", action="store_true", help="look again at papers that already have collaborators")
    a.add_argument("--report", action="store_true", help="print what needs details (Markdown), change nothing else")
    a.add_argument("--no-ask", action="store_true", help="never prompt")
    x = a.parse_args()
    if x.report:
        people = load_people()
        problems = [f"`{f.stem}`: corresponding author not found automatically"
                    for f, fm, _ in ap.load_entries() if "collaborators" not in fm]
        print(report(people, problems))
        return
    people, problems = run(only_new=not x.all, interactive=False if x.no_ask else None)
    r = report(people, problems)
    if r:
        print("\n" + r)


if __name__ == "__main__":
    main()
