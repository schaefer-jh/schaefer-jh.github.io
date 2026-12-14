#!/usr/bin/env python3
"""Create or update a publication entry from a DOI (and optionally a figure).

    python scripts/add_publication.py 10.1107/S2053230X26003675 --image fig.png \
        --tags "Cryo-EM Methods" "Amyloid & Proteinopathy" --corresponding

    python scripts/add_publication.py --inbox _inbox     # process dropped images

What it does
  * Pulls title, authors, journal, date from Crossref.
  * Writes _publications/YYYY_firstauthor.md in the format the site reads.
  * Bolds your name (variants in _config.yml `self_names`).
  * Preprint vs. paper: if you add the journal DOI of a paper whose preprint is
    already on the site (or the other way round), the existing entry is updated
    instead of creating a duplicate. Your image, tags and notes are kept.
  * Looks up PMID/PMCID when PubMed knows the paper.
  * Finds deposited structures via EBI (PDBe, EMDB) by PubMed ID and DOI, plus RCSB by DOI.
  * Adds the collaborating lab (corresponding author, not you or your supervisors), see
    scripts/collaborators.py.
  * Copies the figure to static/img/pub/, resized to at most 1000 px wide (JPEG unless transparent).

Inbox mode: name an image after the DOI with the "/" replaced by "_"
(e.g. 10.1107_S2053230X26003675.png), put it in _inbox/, and run with --inbox.
The GitHub Action does exactly this when you upload a file to _inbox/ on github.com.
"""
from __future__ import annotations

import argparse
import difflib
import html
import json
import re
import shutil
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PUB_DIR = ROOT / "_publications"
IMG_DIR = ROOT / "static" / "img" / "pub"
MAX_W = 1000  # px; images show at ~400 px, so this is sharp on retina screens
UA = "jekyll-site-publication-script/1.0 (mailto:none)"
FIELD_ORDER = [
    "title", "authors", "journal", "citation", "pub_date", "doi", "preprint_doi",
    "preprint_server", "pmid", "pmcid", "image", "tags", "key", "note", "pdf",
    "collaborators", "pdbs", "emdbs", "empiar", "github", "links",
]


JOURNAL_SHORT = {
    "Acta Crystallographica Section F Structural Biology Communications": "Acta Cryst. F",
    "Acta Crystallographica Section D Structural Biology": "Acta Cryst. D",
    "Proceedings of the National Academy of Sciences": "PNAS",
    "Journal of Structural Biology: X": "J. Struct. Biol. X",
}


def config():
    return yaml.safe_load((ROOT / "_config.yml").read_text())


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def crossref(doi):
    return fetch_json("https://api.crossref.org/works/" + urllib.parse.quote(doi))["message"]


def clean_doi(doi):
    doi = doi.strip()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi, flags=re.I)
    return doi.lower()


def clean_title(t):
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"</?(i|em)>", "*", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).strip().rstrip(".")
    return t.replace("* ", "*").replace(" *", " *")


def norm_title(t):
    t = unicodedata.normalize("NFKD", clean_title(t)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def ascii_slug(s):
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss"), ("Ä", "ae"), ("Ö", "oe"), ("Ü", "ue")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", s.lower()) or "x"


def initials(given):
    parts = re.split(r"[\s\-\.]+", given or "")
    return "".join(p[0].upper() for p in parts if p)


def format_authors(authors, self_names, equal=(), corresponding=()):
    """'Surname FM' list, self in bold, * after equal-contribution, # after corresponding."""
    out = []
    selfset = {ascii_slug(n) for n in self_names}
    for a in authors:
        fam = a.get("family") or a.get("name") or ""
        name = f"{fam} {initials(a.get('given', ''))}".strip()
        is_self = ascii_slug(fam) in selfset

        def hit(names):
            return any(ascii_slug(fam) == ascii_slug(x) or (is_self and ascii_slug(x) in selfset) for x in names)
        tag = ("&#42;" if hit(equal) else "") + ("&#35;" if hit(corresponding) else "")
        out.append((f"**{name}**" if is_self else name) + tag)
    return ", ".join(out)


def self_position(authors, self_names):
    selfset = {ascii_slug(n) for n in self_names}
    fams = [ascii_slug(a.get("family", "")) for a in authors]
    return [i for i, f in enumerate(fams) if f in selfset], len(fams)


def date_of(msg):
    for k in ("published-online", "published-print", "published", "issued", "posted"):
        dp = msg.get(k, {}).get("date-parts", [[None]])[0]
        if dp and dp[0]:
            y, m, d = (dp + [1, 1])[:3]
            return f"{y:04d}-{m or 1:02d}-{d or 1:02d}"
    return "1900-01-01"


def citation_of(msg):
    vol, iss, page = msg.get("volume"), msg.get("issue"), msg.get("page") or msg.get("article-number")
    s = ""
    if vol:
        s += vol
    if iss:
        s += f"({iss})"
    if page:
        s += f", {page}" if s else page
    return s or None


def pubmed_ids(doi):
    try:
        d = fetch_json(
            "https://www.ncbi.nlm.nih.gov/pmc/utils/idconv/v1.0/?format=json&tool=site-pubs&ids="
            + urllib.parse.quote(doi))
        rec = d.get("records", [{}])[0]
        pmid, pmcid = rec.get("pmid"), rec.get("pmcid")
        if not pmid:
            e = fetch_json("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&retmode=json&term="
                           + urllib.parse.quote(f"{doi}[doi]"))
            ids = e.get("esearchresult", {}).get("idlist", [])
            pmid = ids[0] if len(ids) == 1 else None
        return pmid, pmcid
    except Exception:
        return None, None


def _doi_variants(doi):
    return sorted({doi, doi.lower(), doi.upper(), doi[:doi.index("/") + 1] + doi[doi.index("/") + 1:].upper()})


def pdb_ids(doi):
    """PDB entries whose primary citation is this DOI (RCSB search API)."""
    q = {"query": {"type": "terminal", "service": "text", "parameters": {
            "attribute": "rcsb_primary_citation.pdbx_database_id_DOI", "operator": "in",
            "value": _doi_variants(doi)}},
         "return_type": "entry", "request_options": {"return_all_hits": True}}
    req = urllib.request.Request("https://search.rcsb.org/rcsbsearch/v2/query", data=json.dumps(q).encode(),
                                 headers={"User-Agent": UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read()
    return sorted(x["identifier"] for x in (json.loads(body)["result_set"] if body else []))


def emdb_ids(doi, pdbs=()):
    """EMDB maps citing this DOI (EBI Search), plus maps linked to the PDB entries."""
    ids = set()
    for v in _doi_variants(doi):
        d = fetch_json("https://www.ebi.ac.uk/ebisearch/ws/rest/emdb?format=json&size=100&query="
                       + urllib.parse.quote(f'DOI:"doi:{v}"'))
        ids |= {e["id"] for e in d.get("entries", [])}
    for code in pdbs:
        try:  # unreleased entries return 404
            d = fetch_json(f"https://data.rcsb.org/rest/v1/core/entry/{code}")
            ids |= set(d.get("rcsb_entry_container_identifiers", {}).get("emdb_ids") or [])
        except Exception:
            pass
    return sorted((i.replace("EMD-", "") for i in ids), key=int)


def pdbe_ids(field, value):
    """PDB IDs from the PDBe search index, e.g. field pubmed_id or citation_doi."""
    q = urllib.parse.quote(f'{field}:"{value}"')
    d = fetch_json(f"https://www.ebi.ac.uk/pdbe/search/pdb/select?q={q}&fl=pdb_id&rows=500&wt=json")
    return {x["pdb_id"].upper() for x in d.get("response", {}).get("docs", [])}


def emdb_by_pubmed(pmid):
    d = fetch_json("https://www.ebi.ac.uk/ebisearch/ws/rest/emdb?format=json&size=100&query="
                   + urllib.parse.quote(f"PUBMED:{pmid}"))
    return {e["id"].replace("EMD-", "") for e in d.get("entries", [])}


def structures(fm):
    """Look up PDB/EMDB IDs for the journal and the preprint DOI. Network errors -> keep old values."""
    pdbs, emdbs = set(fm.get("pdbs") or []), set(str(x) for x in (fm.get("emdbs") or []))
    lookups = []
    if fm.get("pmid"):  # EBI (PDBe, EMDB) by PubMed ID: the most complete source for published papers
        lookups += [lambda: pdbs.update(pdbe_ids("pubmed_id", fm["pmid"])),
                    lambda: emdbs.update(emdb_by_pubmed(fm["pmid"]))]
    for d in filter(None, (fm.get("doi"), fm.get("preprint_doi"))):  # by DOI, also covers preprints
        lookups += [lambda d=d: [pdbs.update(pdbe_ids("citation_doi", v)) for v in _doi_variants(d)],
                    lambda d=d: pdbs.update(pdb_ids(d))]
    for f in lookups:
        try:
            f()
        except Exception as e:
            print(f"  (a structure lookup failed: {e})", file=sys.stderr)
    try:
        for d in filter(None, (fm.get("doi"), fm.get("preprint_doi"))):
            emdbs.update(emdb_ids(d, sorted(pdbs)))
    except Exception as e:
        print(f"  (EMDB lookup failed: {e})", file=sys.stderr)
    return sorted(pdbs), sorted(emdbs, key=int)


def refresh_structures():
    changed = []
    for f, fm, body in load_entries():
        if fm.get("doi") and not fm.get("pmid"):
            pmid, pmcid = pubmed_ids(fm["doi"])
            if pmid:
                fm["pmid"], fm["pmcid"] = pmid, fm.get("pmcid") or pmcid
                changed.append(f"{f.name}: PMID {pmid}")
        pdbs, emdbs = structures(fm)
        if pdbs != (fm.get("pdbs") or []) or emdbs != [str(x) for x in (fm.get("emdbs") or [])] or f"{f.name}: PMID" in " ".join(changed):
            fm["pdbs"], fm["emdbs"] = pdbs, emdbs
            write_entry(f, fm, body)
            changed.append(f"{f.name}: PDB {', '.join(pdbs) or '-'} | EMDB {', '.join(emdbs) or '-'}")
    print("\n".join(changed) or "structures up to date")


def load_entries():
    entries = []
    for f in sorted(PUB_DIR.glob("*.md")):
        text = f.read_text()
        m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
        if not m:
            continue
        entries.append((f, yaml.safe_load(m.group(1)) or {}, m.group(2)))
    return entries


def find_existing(entries, dois, title):
    dois = {d for d in dois if d}
    for f, fm, body in entries:
        if {clean_doi(fm.get("doi") or ""), clean_doi(fm.get("preprint_doi") or "")} & dois:
            return f, fm, body
    nt = norm_title(title)
    for f, fm, body in entries:
        if difflib.SequenceMatcher(None, nt, norm_title(fm.get("title", ""))).ratio() > 0.9:
            return f, fm, body
    return None


def write_entry(path, fm, body=""):
    ordered = {k: fm[k] for k in FIELD_ORDER if fm.get(k) not in (None, "", [])}
    ordered.update({k: v for k, v in fm.items() if k not in ordered and v not in (None, "", [])})
    text = "---\n" + yaml.safe_dump(ordered, sort_keys=False, allow_unicode=True, width=1000) + "---\n" + (body or "")
    path.write_text(text)


def save_image(src, stem):
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    src = str(src)
    tmp = None
    if src.startswith("http"):
        tmp = IMG_DIR / ("_download" + Path(urllib.parse.urlparse(src).path).suffix)
        req = urllib.request.Request(src, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as o:
            shutil.copyfileobj(r, o)
        src = str(tmp)
    try:
        from PIL import Image
        im = Image.open(src)
        if im.mode == "P":
            im = im.convert("RGBA")
        # Keep PNG only when the image really uses transparency; JPEG is ~10x smaller.
        has_alpha = im.mode in ("RGBA", "LA") and im.getchannel("A").getextrema()[0] < 250
        ext = ".png" if has_alpha else ".jpg"
        if im.width > MAX_W:
            im = im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
        dest = IMG_DIR / (stem + ext)
        if ext == ".jpg":
            im.convert("RGB").save(dest, quality=85, optimize=True, progressive=True)
        else:
            im.save(dest, optimize=True)
    except ImportError:
        dest = IMG_DIR / (stem + Path(src).suffix.lower())
        shutil.copy(src, dest)
    if tmp:
        tmp.unlink(missing_ok=True)
    return "/" + dest.relative_to(ROOT).as_posix()


def add(doi, image=None, tags=None, key=None, note=None, equal=(), corresponding=(), quiet=False):
    cfg = config()
    self_names = cfg.get("self_names", [])
    doi = clean_doi(doi)
    msg = crossref(doi)

    # Resolve the preprint <-> journal pair so one paper gives one entry.
    preprint_msg = journal_msg = None
    if msg.get("type") == "posted-content":
        preprint_msg = msg
        rel = msg.get("relation", {}).get("is-preprint-of", [])
        if rel:
            try:
                journal_msg = crossref(rel[0]["id"])
            except Exception:
                pass
    else:
        journal_msg = msg
        rel = msg.get("relation", {}).get("has-preprint", [])
        if rel:
            try:
                preprint_msg = crossref(rel[0]["id"])
            except Exception:
                pass

    main = journal_msg or preprint_msg
    title = clean_title((main.get("title") or ["Untitled"])[0])
    authors = main.get("author", [])
    pos, n = self_position(authors, self_names)

    new = {
        "title": title,
        "authors": format_authors(authors, self_names, equal, corresponding),
        "pub_date": date_of(main),
    }
    if journal_msg:
        new["doi"] = clean_doi(journal_msg["DOI"])
        jn = clean_title((journal_msg.get("container-title") or [""])[0])
        new["journal"] = JOURNAL_SHORT.get(jn, jn)
        new["citation"] = citation_of(journal_msg)
    if preprint_msg:
        new["preprint_doi"] = clean_doi(preprint_msg["DOI"])
        inst = preprint_msg.get("institution") or [{}]
        new["preprint_server"] = inst[0].get("name") or preprint_msg.get("publisher")
    if journal_msg:
        pmid, pmcid = pubmed_ids(new["doi"])
        new["pmid"], new["pmcid"] = pmid, pmcid

    entries = load_entries()
    hit = find_existing(entries, [new.get("doi"), new.get("preprint_doi"), doi], title)
    if hit:
        path, fm, body = hit
        # Keep the hand-curated fields and the hand-edited author markers.
        keep_authors = "&#42;" in (fm.get("authors") or "") or "&#35;" in (fm.get("authors") or "")
        if journal_msg and fm.get("note") and re.search(r"revision|review|accepted|submitted", fm["note"], re.I):
            fm["note"] = None  # "under revision" no longer applies once the journal version is out
        for k, v in new.items():
            if k == "authors" and keep_authors and not (equal or corresponding):
                continue
            if v:
                fm[k] = v
        action = "updated"
    else:
        year = new["pub_date"][:4]
        first = ascii_slug(authors[0].get("family", "x")) if authors else "x"
        stem, i = f"{year}_{first}", 2
        while (PUB_DIR / f"{stem}.md").exists():
            stem, i = f"{year}_{first}_{i}", i + 1
        path, fm, body = PUB_DIR / f"{stem}.md", new, ""
        # Key publication = you are first or last author (or marked corresponding).
        fm["key"] = bool(pos and (pos[0] == 0 or pos[-1] == n - 1)) or bool(corresponding and any(
            ascii_slug(c) in {ascii_slug(s) for s in self_names} for c in corresponding))
        action = "created"

    if key is not None:
        fm["key"] = key
    if tags:
        fm["tags"] = sorted(set((fm.get("tags") or []) + list(tags)))
    if note is not None:
        fm["note"] = note or None
    if image:
        fm["image"] = save_image(image, path.stem)
    fm["pdbs"], fm["emdbs"] = structures(fm)

    PUB_DIR.mkdir(exist_ok=True)
    write_entry(path, fm, body)
    if not quiet:
        print(f"{action}: {path.relative_to(ROOT)}  ({fm['title'][:70]})")
    if "collaborators" not in fm:
        try:  # collaborating lab (corresponding author); asks at the terminal if it can't tell
            import collaborators
            _, problems = collaborators.run(stems=[path.stem], quiet=quiet)
            people = collaborators.load_people()
            r = collaborators.report({k: people[k] for k in collaborators.missing_details(people)}, problems)
            if r and not quiet:
                print(r)
        except Exception as e:
            print(f"  (collaborator lookup failed: {e})", file=sys.stderr)
    return path, action


def process_inbox(inbox):
    inbox = ROOT / inbox
    done = []
    for f in sorted(inbox.iterdir()):
        if f.name.startswith(".") or f.suffix.lower() not in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".gif", ".webp"):
            continue
        doi = f.stem.replace("_", "/", 1)
        try:
            path, action = add(doi, image=f)
            f.unlink()
            done.append(f"{action} {path.name} from {doi}")
        except Exception as e:  # keep going; report at the end
            done.append(f"FAILED {f.name}: {e}")
    print("\n".join(done) or "inbox empty")
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("doi", nargs="?")
    ap.add_argument("--image", help="figure file or URL")
    ap.add_argument("--tags", nargs="*", help="topic tags (see _data/publication_tags.yml)")
    ap.add_argument("--key", dest="key", action="store_true", default=None, help="mark as key publication")
    ap.add_argument("--not-key", dest="key", action="store_false")
    ap.add_argument("--note", help='short note, e.g. "Under revision at Nat. Commun."')
    ap.add_argument("--equal", nargs="*", default=(), help="surnames with equal contribution (*)")
    ap.add_argument("--corresponding", nargs="*", default=None,
                    help="surnames of corresponding authors (#); with no names: yourself")
    ap.add_argument("--inbox", help="process images named after DOIs in this folder")
    ap.add_argument("--refresh-structures", action="store_true",
                    help="look up PDB/EMDB IDs for every paper (e.g. after a preprint's entries are released)")
    a = ap.parse_args()
    if a.refresh_structures:
        refresh_structures()
        return
    if a.inbox:
        process_inbox(a.inbox)
        return
    if not a.doi:
        ap.error("give a DOI or --inbox")
    corr = a.corresponding
    if corr is not None and not corr:
        corr = [config()["self_names"][0]]
    add(a.doi, a.image, a.tags, a.key, a.note, a.equal, corr or ())


if __name__ == "__main__":
    sys.exit(main())
