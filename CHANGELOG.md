# Changelog

All notable changes to labinacan are listed here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.29] - 2026-12-23

### Fixed

- The literature map keeps its regions when the index gives no review a section (open-familyoffice#3850). A project can generate `docs/literature/README.md`, so a fresh checkout has none. Then no region had a name, and `named_regions` merged them all into one. They now stay as `Region <n>`.
- The literature map's queue holds every open issue with the label. It stopped at 500. `queued` now reads GitHub's REST list with `gh api --paginate`, because `gh issue list --label` searches, and a search stops at 1000.

### Added

- `python -m labinacan.literature_map` warns when the map has one region, and when no region has a section's name.

## [0.1.28] - 2026-12-17

### Changed

- A forked child of the build saves the personal-data matches that it finds (openinterpretability#13791). The page workers of `site.parallel.render_in_parallel` and the child of `site.parallel.in_background` call `site.pii.save_spans()` before they return. Before, only the parent saved its matches, so a child's matches were lost when it exited, and each build searched the same text again. A project no longer needs its own save in each child.

## [0.1.27] - 2026-12-17

### Changed

- The package's comments name no GitHub owner. `site/css.py` and `templates/_map_theme.html` named the owner of the projects that cite an issue. A project's check that no generic file holds one of its own values (such as its maintainer's handle) failed on them. A comment now names only the repository and the issue, such as `open-familyoffice#3297`.

## [0.1.26] - 2026-12-17

### Changed

- The stylesheet build reads a site's class names in about a third of the time, and finds the same names (8W9aG/openinterpretability#13791). `site.css.candidates` searched each page with one case-insensitive pattern of two alternatives, and split each match into words. On a site of 26,003 pages (4.3 GB), that took 96 s of the step's 100 s. It now searches with two patterns, `ATTRIBUTE` and `SCRIPT`, collects each different text once, and splits each text once. On the same site, the scan takes 35 s and finds the same 139,219 words. Of the 35 s, about 16 s is the time to read the pages. `CLASSES` is gone.

## [0.1.25] - 2026-12-17

### Changed

- A build keeps each paper's PDF, and prints it again only when its inputs change (open-familyoffice#3339). The key is a SHA-256 of the print page (the paper, its inlined figures and its fonts), of `site/paper_pdf.py`'s source, and of Chrome's `--version` line. It holds no clock. A hit copies the kept file, and Chrome isn't started. The PDFs are files in `~/.cache/<command>/paper-pdf/`, the folder that `make -s cache-dir` prints and the deploy restores. `<PREFIX>_PDF_CACHE` moves the folder, or turns the cache off with `off`. After the papers, a build that ran with Chrome deletes each kept file that it didn't use.
- The PDFs that aren't in the cache print in up to 3 threads at once, each with its own Chrome. `<PREFIX>_PDF_JOBS` changes the number. The pages are written after the prints, in the same order as before. The count line says how many PDFs came from the cache: `Printed 76 of 76 paper PDFs (75 from the cache).`
- `paper_pdf.write_pdf` takes a `PdfCache` as a new last argument, which is optional.

## [0.1.24] - 2026-12-17

### Changed

- `python -m labinacan.literature_map` is faster, and writes the same map (#11). The new `literature_map_embed` keeps each text's embedding in `~/.cache/<command>/`, by the model and the text's SHA-256, so only a new or changed text is embedded, and PyTorch isn't loaded when none is. The model loads from the local Hugging Face cache without asking the Hub, when it is there. The 32 seeds run in up to `MAX_JOBS = 4` processes, and `layouts` has the new argument `jobs`.

## [0.1.23] - 2026-12-17

### Changed

- Hovering over a callout card of the literature map shows its paper's hover card, with the full title (#22).

### Fixed

- The text of the literature map's callout cards stays inside the cards (#22). Titles wrapped at 30 characters, whatever their width. They now wrap by width, with the new `site.text_width`, which holds each character's widest advance in the common system fonts. A word wider than a line breaks at its hyphens, or is set smaller when it has none.
- A callout title longer than 3 lines ends with "…". The rest was dropped with no sign. A credit that is still too wide as "First author et al., year" is cut the same way, authors joined with "&" are now shortened too, and a credit with one author never gets "et al.".

## [0.1.22] - 2026-12-17

### Fixed

- On the literature map, the browser's own tooltip no longer covers the map's hover card (#23). Each dot's link had an SVG `<title>`, which browsers show as a tooltip. The link now has the same text in an `aria-label`, so its name for screen readers is unchanged. The hover card still shows on keyboard focus.

## [0.1.21] - 2026-12-17

### Fixed

- The site's stylesheet styles `prose` blocks again (8W9aG/open-familyoffice#3297). The Play CDN loaded Tailwind's typography plugin, and the build with the standalone CLI (`site.css`) did not, so every page's Markdown had no heading sizes, no list bullets and no paragraph spacing. `css.config` now loads the plugins in `css.PLUGINS`, `@tailwindcss/typography`, which the CLI includes, so `prose` and `dark:prose-invert` have their rules.

## [0.1.20] - 2026-12-16

### Changed

- `deploy` deletes after the cache purge, and sends its deletes in parallel (8W9aG/openinterpretability#13546). On 2026-12-15 a deploy spent 5.5 minutes in 3 `DeleteObjects` requests, 4.7 of them in the first, and the purge waited for all of them, so the cache served the old pages for that time. The new `sync.r2.delete_keys` deletes in batches of `DELETE_BATCH = 250` keys, `DELETE_WORKERS = 8` batches at once, and a failed batch raises `SyncError`. `sync_directory` uses it, and its new `defer_deletes` argument uploads and deletes nothing, so that `deploy` can upload, purge, then delete. An object that waits for its delete is safe: no new page and no new Pagefind entry file names it. The summary line `Uploaded N, ...` now comes after the deletes.

## [0.1.19] - 2026-12-10

### Fixed

- A DOI or a URL is no longer redacted as personal data (8W9aG/open-familyoffice#2478). Presidio's phone recogniser read `2016.42.4.059` in the DOI `10.3905/jpm.2016.42.4.059` as a phone number, so a site showed `doi.org/10.3905/jpm.[removed]`. `sensitive.pii_matches` now drops a match that lies inside a DOI (`10.<4 to 9 digits>/...`) or a URL (`<scheme>://...`), unless it is an email, which a URL's query can hold. A phone number or IP address outside the link is still found. The change to `sensitive.py` starts a new span cache (`site.pii`).

## [0.1.18] - 2026-12-04

### Fixed

- A paper's PDF that fails to print is no longer lost with no message (8W9aG/openinterpretability#6723). `paper_pdf.print_pdf` tries a failed print again, `ATTEMPTS = 2` times in total, and prints one line for each failure with the paper's folder and the reason: a timeout, an error that stopped Chrome from starting, or no PDF with Chrome's exit code and the last line of its standard error. After the last failure it deletes a `paper.pdf` that is not a PDF. The new `print_attempt` runs Chrome one time and returns that reason, and `is_pdf` checks the PDF signature.
- `sections.render_research` prints `Printed N of M paper PDFs.` when it has a Chrome, and names each paper that got no PDF. Interactive papers are not counted. A build's log then shows a missing PDF.

## [0.1.17] - 2026-12-04

### Added

- Structured data for search engines (8W9aG/openinterpretability#6667), in `labinacan.site.structured_data`. A paper page has Google Scholar's Highwire Press tags (`citation_title`, one `citation_author` per author in order, `citation_publication_date`, `citation_abstract_html_url` and, when the page links a PDF, `citation_pdf_url`) and a Schema.org `ScholarlyArticle` JSON-LD block. Both come from the paper's metadata file (`CITATION.cff`) and its first paragraph, the abstract. A draft, or a paper with no metadata file, gets neither. The default home page has the `WebSite` and `Organization`, with the concept DOI of the project's root `CITATION.cff` when it names one.
- `site_base.html` has a `structured_data` block in `<head>`, empty by default.
- `ProjectConfig.root`: the folder of the `pyproject.toml` that the config came from. `Paper.meta`: the paper's metadata file, read once (`read_meta`).

### Changed

- A project that renders labinacan's templates with its own Jinja environment must call `structured_data.register(env)`, because `paper.html` and `index.html` call its functions. `build.environment()` does this.

## [0.1.16] - 2026-12-04

### Fixed

- A lost social state no longer stops a new paper from being posted (8W9aG/openinterpretability#8871). `social post --bucket B` keeps the state in the site's R2 bucket, at `.social/x.json` (`labinacan.social.remote`): it fetches the state before the run, and uploads it after, also after a failed post. The deploy kept the state in the GitHub Actions cache, which GitHub evicts and scopes to the ref that saved it. A deploy that found no state seeded every entry, posted nothing and stayed green, so a paper published then was never posted. `deploy --delete` never deletes `.social/` (`PROTECTED_PREFIXES`).

### Changed

- A missing state is an error. `social.run.run()` raises `MissingState`, and `social post` fails, unless `--seed` (`seed=True`) is given. A seed records every entry as seen and then posts the `--repost` entries, so one run can start the state and post a missed entry. Before, `--repost` waited for a second run.

## [0.1.15] - 2026-12-04

### Changed

- `literature_map` writes `median_compactness` to `map.json`: the median compactness of the seeds' layouts that have at least 2 regions, or 0.0 when none has 2 (8W9aG/openinterpretability#8916). `MIN_MEDIAN_COMPACT` (0.70) replaces `MIN_COMPACT`, and `report()` warns when the median is under it. The kept layout is still the most compact one. The best of 32 seeds depends on one lucky seed, so one new page could change it a lot. On 301 reviews and 206 queued papers, the median of 32 seeds was 0.7416, and one broad review moved it to 0.7185. A bar of 0.75 failed both, so the bar is 0.70.
- New functions `layouts()`, `kept()` and `median_compactness()`. `most_compact()` is now `kept(layouts(...))`.

## [0.1.14] - 2026-12-04

### Changed

- `literature_map` tries 32 seeds (`SEEDS`), not 8, and `MIN_COMPACT` is 0.75, not 0.8 (8W9aG/openinterpretability#8892). On 297 reviews, a seed with at least 2 regions gave compactness 0.63 to 0.83, with a median near 0.71. Only 3 of the 8 old seeds reached 0.8, so one new page could make the map fail its test. One seed reaches 0.75 about 1 time in 4, so with 32 seeds a map that fails is very unlikely. Each seed takes about 1 second.

## [0.1.13] - 2026-12-03

### Fixed

- `literature_map.most_compact()` no longer keeps a layout with one region. A one-region layout always has compactness 1.0, so it won over every real layout, and the map could collapse to one region. A layout with at least 2 regions now wins over a layout with one region. A one-region layout is kept only when every seed gives one region.

## [0.1.12] - 2026-12-03

### Fixed

- A draft post's breadcrumb reaches the Posts index. `post.html` linked *Posts* as `../index.html`, which from a draft at `posts/drafts/<slug>/` is `posts/drafts/index.html`, a page that does not exist. It now links `{{ root }}posts/index.html`. `paper.html` links *Research* the same way, for a draft paper.

## [0.1.11] - 2026-12-03

### Fixed

- The package's code names no project. Two comments of 0.1.10, in `literature_map_view.py` and `_map_theme.html`, named the project whose issue asked for the change. A project's test that no generic file holds its values failed on them.
- `scripts/template_paths.txt` names the package, so `scripts/check_leftovers.py` checks its files. Before, the list was missing, and the check read no file.

## [0.1.10] - 2026-12-03

### Fixed

- The cluster maps keep their text at one size while the map fills the width (8W9aG/openinterpretability#5666). A group with the class `map-fixed` keeps its size in CSS pixels. `_map_theme.html` sets `--map-unscale` on each map's SVG, the viewBox width divided by the drawn width, and scales each such group by it about its `transform-origin`. The literature map's region badges and callout cards use the class. Before, the map scaled its text with the page, from about 6 px on a phone to about 18 px on a wide screen. When a card would grow past `literature_map_view.CARD_GROWTH` (1.071) in SVG units, out of its margin or onto the next card, the SVG gets the class `cramped` and the callout cards hide. The hover card still names each paper.

## [0.1.9] - 2026-12-02

### Fixed

- `sync.r2.purge_cloudflare_cache` tries a purge request again after a timeout, a connection error, an HTTP 5xx or a 429. It makes up to `PURGE_ATTEMPTS` (5) tries, with waits from `PURGE_BACKOFF_S` (2 s) that double. Before, one TLS handshake timeout failed a deploy whose files had already uploaded (8W9aG/openinterpretability#8307). Any other HTTP error, and a reply that says `success: false`, still fails at once.

## [0.1.8] - 2026-11-27

### Fixed

- `labinacan.literature_map` gives a project with one review a valid map. The review sits at 0.5 on each axis, where before its coordinates were NaN, which is not JSON. A review is never its own neighbour, where before a map with no more reviews than `NEIGHBOURS` listed each review among its neighbours.

## [0.1.7] - 2026-11-27

### Added

- `labinacan.literature_map` writes `docs/literature/map.json`, the layout that the site's literature index draws. A project runs `python -m labinacan.literature_map`, or `literature-map` on its own CLI (`site_commands` now mounts it), in its root, with the new `map` extra (sentence-transformers, umap-learn, leidenalg and igraph). The package imports without the extra. Before, each project kept its own copy of the script.
- `[tool.labinacan] literature_repo` and `literature_label` name the GitHub repository and the label of the open issues that the map shows as queued papers. The defaults are the project's `Repository` URL and `"area: literature"`. With `literature_repo = ""`, or without `gh`, the map has no queued papers.
- `labinacan.literature_map.missing_from_map(root)` gives the reviews in a project's `docs/literature/` that its `map.json` does not place, or places from older text. A project's test asserts that it is empty.

## [0.1.6] - 2026-11-27

### Added

- `labinacan.site.build.build` and `main` take `sections`: the project's own sections, such as the pages of its units. Each one takes the renderer and runs after the project's own pages. A project calls `main(sections=...)` from its own module, and points `BUILD_COMMAND` in its Makefile at that module.

## [0.1.5] - 2026-11-27

### Added

- `[tool.labinacan] paper_meta` names each paper's metadata file, such as `"paper.yml"` for a project with no citation file per paper. The default is `"CITATION.cff"`. The site reads a paper's authors and its alphaXiv URL from that file.

### Fixed

- A paper's page links "Cite" only when the paper's folder has a `CITATION.cff`. Before, the link pointed at the file whether or not it existed.

## [0.1.4] - 2026-11-27

### Changed

- `deploy` uploads with rclone when it is installed (`--uploader auto`, the default), or with boto3 (`--uploader boto`). rclone copies the files in the same groups, assets before pages, with each group's Cache-Control and Content-Type. Each file goes up in one part, so its ETag stays its MD5. The credentials reach rclone in its environment, not on its command line.
- The boto3 client keeps one connection for each upload thread, and the default is 64 threads. Before, botocore's pool of 10 connections held most of the 32 threads back.
- A change of more than 3,000 short-cache URLs purges the whole Cloudflare zone in one request, in place of thousands of 30-URL requests.

## [0.1.3] - 2026-11-27

### Fixed

- Maths refuses a formula whose MathML holds markup other than MathML's own elements and attributes. The build stops with a `MathsError` that names the formula.

## [0.1.2] - 2026-11-27

### Fixed

- A site with more pages than one sitemap holds (50,000) builds again. `sitemap.xml` becomes a sitemap index, and `sitemap-1.xml`, `sitemap-2.xml` and so on hold the pages. Before, the build stopped with an error. A site at or under the limit keeps one `sitemap.xml`, byte for byte as before. A build removes the parts that a larger build left.

### Added

- CI checks that no word of another project is left in the package (`scripts/check_leftovers.py`, with the template's list of words). The baseline is empty.

## [0.1.1] - 2026-11-26

### Fixed

- An installed labinacan reads the project's `docs/literature/` and `CHANGELOG.md` from the folder that the build runs in. Before, it looked beside its own files in `site-packages/`, so a build from PyPI wrote no literature pages, no literature feed and no Changelog page, and raised no error.

### Added

- A `py.typed` marker, so that a project's type checker reads labinacan's annotations.

## [0.1.0] - 2026-11-26

### Added

- The first release of labinacan as a package of its own, from the `labinacan/` folder of [Open Interpretability](https://github.com/8W9aG/openinterpretability): the site build, the brand, the figure and motion pipeline, the social threads and the upload to R2.
- Extras `r2` (boto3) and `pii` (presidio-analyzer), so that the base install stays small.

### Fixed

- A changelog with no version heading no longer stops the site build.
