# Ash Build site generator

This branch holds the source that builds ashbuild.app and every app subdomain.
The live site is the `main` branch; GitHub Actions uploads `main` to Namecheap over FTP.
Nothing on this branch is deployed.

## What it does

- `data/studio.yaml` and `data/apps/<slug>.yaml` hold the page copy, colours and images.
- `templates/` holds the page layouts (home, app landing, document, 404).
- `static/ash.css` is the shared design system. It is copied into `ui/` of every site.
- Legal pages (privacy, terms, support, delete data) are read from the existing site and
  re-wrapped in the new layout. Their text is never rewritten.

## Run it

```bash
pip install beautifulsoup4 lxml jinja2 pyyaml pillow fonttools brotli
git clone https://github.com/sahelummm-cpu/ashbuild.app-site site      # main branch
cp -a site orig && rm -rf orig/.git                                       # read-only copy
ASH_ORIG=$PWD/orig ASH_OUT=$PWD/site python3 build.py                     # every site + homepage
ASH_ORIG=$PWD/orig ASH_OUT=$PWD/site python3 build.py veil gemrings       # only these apps
```

Running it twice gives identical files.

## Add a new app

1. Put the app's files in `site/apps/<slug>/` (icon, screenshots, `privacy/index.html`,
   `terms/index.html`, `support/index.html`, `delete-account/index.html`, `app-ads.txt`).
2. Copy a similar file in `data/apps/` to `<slug>.yaml` and edit it.
3. Add the slug to a group in `data/studio.yaml`, run the build, then re-run `brand/og.py`.
4. In cPanel, point `<slug>.ashbuild.app` at `public_html/apps/<slug>`.

## Checks

`checks/serve.py` serves the site locally the way cPanel does (`<slug>.localhost:8765`).
Then run `linkcheck.py`, `verify_docs.py` (legal text unchanged) and `axe.py` (accessibility).
