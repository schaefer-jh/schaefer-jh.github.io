# Website

Personal (and future lab) website of Jan-Hannes Schäfer. Jekyll 4, no CSS framework,
built and deployed by GitHub Actions. Design follows the
[Grotjahn Lab](https://github.com/GrotjahnLab/GrotjahnLab.github.io) (banner, slim nav) and the
[Fraser Lab](https://github.com/fraser-lab/fraser-lab.github.io) (one file per paper, filters).

## Where things live

| What | File |
|---|---|
| Name, lab mode, tagline | `_config.yml` |
| Email, address, profile links, headshot | `_data/profile.yml` |
| Navigation | `_data/navigation.yml` |
| Home page text | `index.md` |
| Research themes | `_data/research.yml` (+ intro in `research/index.html`) |
| Publications | `_publications/YYYY_firstauthor.md`, figures in `static/img/pub/` |
| Publication topic filters | `_data/publication_tags.yml` |
| Collaborating labs on publications | `_data/collaborators.yml` (+ `collaborators:` in each paper) |
| News | `_news/*.md` (one short file per item) |
| Gallery | `_data/gallery.yml`, images in `static/img/gallery/` |
| Lab members (when lab_mode is on) | `_members/*.md` |
| Logo (header mark) | `_includes/logo-mark.svg` |
| Favicon | `favicon.ico`, `static/img/favicon.svg`, `static/img/apple-touch-icon.png` |
| Hidden pages (Join, People) | `published: false` in their front matter |
| CV PDF | `static/pdf/JHSchaefer_CV.pdf` (button appears when the file exists) |

## Adding a publication

Pick whichever is handiest:

1. **On github.com, no setup:** Actions → *Add publication* → *Run workflow* → paste the DOI
   (optional: tags, note, "I am corresponding").
2. **With a figure, on github.com:** open `_inbox/` → *Add file* → *Upload files*, and upload the
   figure named after the DOI with `/` replaced by `_` (e.g. `10.1107_S2053230X26003675.png`).
3. **Locally:**
   ```bash
   python3 -m venv .venv && .venv/bin/pip install pyyaml pillow
   .venv/bin/python scripts/add_publication.py 10.1107/S2053230X26003675 --image fig.png \
       --tags "Cryo-EM Methods" --corresponding
   ```

The script fetches everything from Crossref (and PubMed IDs), finds deposited structures (PDB
entries via RCSB and EMDB maps via EBI, for both the journal and preprint DOI), bolds your name,
resizes the figure, and marks the paper as "key" if you are first or last author. Adding the **journal DOI of
a paper whose preprint is already listed updates that entry** instead of duplicating it, keeping
your figure and tags. Afterwards you can hand-edit the file, e.g. add `&#42;` (equal contribution),
`empiar:`, `github:`, `links:` or `image_credit:` (shown under a figure taken from a journal).

**Collaborating labs.** Each paper shows its collaborating lab ("In collaboration with Lena Pernas,
UCLA, lab website"): the corresponding authors, minus you and the `supervisors` in `_config.yml`.
`scripts/collaborators.py` reads them from bioRxiv and Europe PMC, shortens the institution with ROR,
and takes the lab website from the person's ORCID record. What it cannot find, it asks for at the
terminal (`.venv/bin/python scripts/collaborators.py`) or lists in the weekly issue. Fix or add
details in `_data/collaborators.yml` (`url: ''` = no website, stop asking); `collaborators: false` in
a paper means none.

Every Monday, *Check for new publications* adds newly released PDB/EMDB entries and collaborating labs, compares the site
with ORCID, and opens an issue listing missing papers and preprints that have since been published.

## Preview locally

```bash
bundle install
bundle exec jekyll serve      # http://localhost:4000
```

## Growing into a lab (later)

The *Join* and *People* pages exist but are not published. When the time comes: remove
`published: false` from `join/index.md` and `people/index.html`, delete `hidden: true` for join in
`_data/navigation.yml`, and set `lab_mode: true` in `_config.yml` (the navbar then shows
"Schäfer Lab" and the *people* link). Add one file per person in `_members/` (position: PI, Postdoc, Graduate Student, Staff,
Undergraduate or Alumni).
