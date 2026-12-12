# jhschaefer.de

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
| Research themes | `_data/research.yml` (+ intro in `research/index.md`) |
| Publications | `_publications/YYYY_firstauthor.md`, figures in `static/img/pub/` |
| Publication topic filters | `_data/publication_tags.yml` |
| News | `_news/*.md` (one short file per item) |
| Gallery | `_data/gallery.yml`, images in `static/img/gallery/` |
| Lab members (when lab_mode is on) | `_members/*.md` |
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

The script fetches everything from Crossref (and PubMed IDs), bolds your name, resizes the
figure, and marks the paper as "key" if you are first or last author. Adding the **journal DOI of
a paper whose preprint is already listed updates that entry** instead of duplicating it, keeping
your figure and tags. Afterwards you can hand-edit the file, e.g. add `&#42;` (equal contribution),
`pdbs:`, `emdbs:`, `github:` or `links:`.

Every Monday, *Check for new publications* compares the site with ORCID and opens an issue
listing missing papers and preprints that have since been published.

## Preview locally

```bash
bundle install
bundle exec jekyll serve      # http://localhost:4000
```

## Growing into a lab

Set `lab_mode: true` in `_config.yml`: the navbar shows "Schäfer Lab" and a *people* page
appears. Add one file per person in `_members/` (position: PI, Postdoc, Graduate Student, Staff,
Undergraduate or Alumni).
