# Fengyan (Daniel) Lin — Personal Homepage

Static academic homepage built from Markdown + YAML content with zero frontend framework dependencies.

## Repository Structure

- `contents/` — Markdown & YAML content sources:
  - `bio.md`, `news.md`, `service.md`, `miscellaneous.md` — page sections
  - `authors.yaml` — shared author directory (`url` / `emphasis`, auto-matching `*`, `†`, `‡` suffixes)
  - `publications/*.md` — one file per paper (copy from [templates/publication.md](templates/publication.md))
- `templates/` — HTML page shell ([index.html](templates/index.html)) and publication starter template
- `assets/` — single stylesheet (`css/site.css`) and client script (`js/site.js`)
- `images/`, `pdf/`, `slides/` — portraits, crests, custom SVG icons, teasers, CV, and paper files
- `scripts/` — static builder (`build.py`), live-reload server (`dev_server.py`), and Python/Node test suites

## Local Preview & Deployment

Double-click [preview.command](preview.command) to start the local preview (first launch requires Python 3.10+ and installs `requirements.txt` into `.venv/`). Saving any file under `contents/`, `templates/`, or `assets/` automatically rebuilds and reloads the browser.

For GitHub Pages (**Settings → Pages → Source → GitHub Actions**), [.github/workflows/pages.yml](.github/workflows/pages.yml) runs all Python & Node tests, builds `index.html` and `data/*.json` (which are gitignored and never committed), and deploys on pushes to `main`.
