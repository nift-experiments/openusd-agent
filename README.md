# Pixar OpenUSD — agent-optimised Nift migration

**Operation Imagineering · unofficial Nift Labs experiment · Nift v4.24.0**  
Not affiliated with, authorised by, sponsored by or endorsed by Pixar OpenUSD or any related company or foundation.

## Pinned inputs and licences

- Upstream: https://github.com/PixarAnimationStudios/OpenUSD @ `c90657089762f2031ee24a0f253b545c18c53840` (27.02)
- Stack: Sphinx user guides + Doxygen C++ API reference
- Licences: TOST-1.0 upstream; experiment tooling Apache-2.0
- See `ATTRIBUTION.md`, `upstream-provenance.json` and `LICENSE` (experiment tooling Apache-2.0).


## Architecture (agent-optimised · agent-primary maintenance)

Sphinx still generates user guide content and Doxygen still extracts the C++ API; Nift templates render both families in a lightweight docs design with a small vanilla sidebar/search/theme controller. No Sphinx/RTD or Doxygen HTML shell JS/CSS is shipped. Doxygen runs with graph generation disabled (HAVE_DOT=NO) because inheritance is preserved as structured links rather than rendered graph images.

Nift remains a build/publication and dependency layer; upstream compilers/parsers/generators listed above continue to own their domains. No Nift core modifications were made.

## Verified results

- Site verification: **0 issues**; route parity 154 expected / 154 produced; content mismatches 0; link audit 2578 links / 1204 anchors / 0 issues.
- API verification: **0 issues**; 6620/6620 compound pages, 67522/67522 members, 67522 signatures, 21402/21402 doc-comment checks; 127735 links/10234 anchors; negative controls detected 4/4.

Full structured reports: `verification/verify-site.json`, `verification/verify-api.json`, `verification/negative-site.json`; raw benchmark samples: `benchmarks/results.json`.

## Measured performance (single Linode g6-dedicated-4, 4 dedicated vCPU / 8 GiB, us-sea, Ubuntu 24.04)

- Upstream baseline: Doxygen full HTML+XML **278.02 s** (peak 839 MiB) + Sphinx guides **52.74 s** + API copy **4.06 s** = **334.82 s**; 8,420 Doxygen HTML + 154 guide HTML, 1.2 GB API output, JS 11.9 MB.
- Corrected extraction: Doxygen direct with HAVE_DOT=NO took **37.39 s** and produced **6,620 compound records** (6,465 class/stable compounds plus 155 documentation/extra compounds incl. extras and markdown pages; initial baseline staging missed markdown docs and was corrected after audit). Final Nift output has **6,782 routes**.
- Fair complete pipeline estimate **~147.5 s** = Doxygen XML extraction 37.39 s + Sphinx guides 52.74 s + XML→JSON ~25.5 s + prepare 26.0 s + Nift render 6.4 s. Measured benchmark on the 6,458-compound revision was **146.45 s**; final corpus is ~2% larger, so values are qualified observations.
- Nift-only no-change **6.580 s (n=5; range 6.492–6.736)**; template edit all pages **7.016 s (n=3; range 6.989–7.065)**; targeted guide/API **30.9 ms / 92.2 ms**; search index **4.266 s (n=3; range 4.256–4.304)**; API extract+prepare **27.007 s (n=2; range 26.997–27.017)**.
- Output 6,620 HTML pages, 6,704 files, 83.1 MB, JS 5.0 KB, CSS 9.3 KB; initial-route JS 5.0 KB. Verified 6,620/6,620 compound pages, 67,521 members/signatures, 21,401 doc-comment probes, 1,458 inheritance links; guide 154/154 route and content parity; zero browser interaction errors; sampled axe checks.

Medians with sample counts/range are in `benchmarks/results.json`; expensive upstream pipelines are qualified observations as noted. Benchmark scripts are in `verification/` (copied from campaign scripts) and `scripts/`.

## Reproduce

```sh
# 1. Obtain the pinned upstream source and lockfiles (see investigation/EXTERNAL-INPUTS.md)
# 2. Generate the required upstream stage (Sphinx / Doxygen XML / sbt mdoc / Eleventy source / Next build reference)
# 3. Prepare Nift contexts (paths depend on local checkout)
python3 scripts/prepare.py --help   # project-specific options; see investigation/BASELINE.md
# 4. Publish and verify
nift build --all
python3 verification/verify_sites.py --help
```

The published repository intentionally omits generated pages, dependency trees, lock caches and (for Disney) upstream copyrighted content. Upstream build outputs and source checkouts for OpenUSD/Newton are large and acquired from the pinned revisions; Doxygen extraction is performed by `scripts/doxygen_extract.py` where applicable. Full commands and tool versions are recorded in `investigation/BASELINE.md` and the campaign evidence.

## Known divergences and limitations

- Doxygen graph images (`HAVE_DOT=YES`) and source-browser HTML pages are not reproduced; inheritance is preserved as structured base/derived links and source references link to pinned GitHub lines. This also explains the faster Nift extraction stage (Doxygen HAVE_DOT=NO, ~37 s vs full HTML+dot ~278 s).
- Initial Doxygen baseline staging omitted markdown documentation files under pxr/** and extras/**; corrected extraction contains 6,620 compound records including 155 documentation/extra compounds; the full Doxygen baseline timing came from the earlier 6,465-compound run and is qualified.
- Doxygen auxiliary member-list, alphabetical index, source-view and graph pages are represented by the migration index pages (annotated, classes, files, namespaces, modules, pages, hierarchy) rather than cloned one-for-one.
- Upstream guide links to removed/old page IDs and anchors (e.g. `/display/usddoc/…`, old markdown page IDs, `class_sdf_time_code`) were repaired to live pages, existing anchors, pinned GitHub source or root-relative `/api/…` links; one stale Sphinx link was mapped to the GitHub source file. These repairs are logged in prepare.py and README verification.

## Maintenance and reproduction notes

- Main migration workbook: `MIGRATION.md`; operational handover: `HANDOVER.md`; agent instructions: `AGENTS.md`.
- Incremental behaviour uses Nift tracked-page/dependency state; generated contexts, outputs, subject caches and large acquired inputs are not committed.
- See `investigation/` for baseline, external inputs, parity contract, known divergences and status.

## Licence

Experiment tooling, templates and newly authored scripts: Apache-2.0. Upstream content remains under its upstream licence/notice; see `ATTRIBUTION.md`.
