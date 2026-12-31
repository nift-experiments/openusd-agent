# Round 9 — engineering, certification and task caching

Compact durable execution evidence for Round 9 is in `benchmarks/round9-results.json` and `verification/round9-*.json`; campaign-wide raw evidence is in the Operation Imagineering campaign `evidence/round9/` directory.

## Round 9 changes and results
- Fixed parallel API body-generation memory amplification: the worker returned the entire signature map for every compound; bounded per-compound values and worker recycling make 4-worker body generation finish in ~1.6–2.2 s with bounded memory and byte-identical output (verified against sequential).
- Faster Doxygen XML extraction: lxml-backed XML parsing plus single-read fast XML map scanning; byte-identical 6,621-compound corpus against baseline output. Cold extraction: **6.24 s** on 8 vCPU, **6.93 s** pinned to 4 vCPU (target <10 s met).
- Complete cache-empty pipeline (fresh Doxygen 33.2 s + extraction 6.2 s + publication 11.1 s): **50.56 s** (target <60 s met). Guide source root staging moved out of docs so guide count remains 154; total pages 6,783 (6,621 compounds + 8 index pages + 154 guides), one extra directory compound versus historic 6,620 reconciled to absolute Doxygen staging path.
- Fresh verification: API 6,621/6,621 pages, 67,523 members/signatures, 21,402 docs, 0 issues, 4/4 API negative controls; site guides 0 issues, 4/4 guide negative controls; add/rename/delete/inheritance API mutations all matched clean rebuilds and restored baseline.

## Task runner (Nift v4.25.0)
`stage-external-inputs` (where required) runs uncached and content-hashes every external source tree, toolchain identity and environment value into `.task-inputs.json`, which is a declared input of the cached `publish` task. External edits with preserved mtimes therefore invalidate publication; reverting restores the prior cache hit. Cache schema version is recorded in `verification/task-cache-schema.json`. Where no external inputs exist, local authored sources, scripts, templates, schema file and toolchains are declared directly.

Tested: clean execution, unchanged up-to-date, deleted-output restoration, local-state loss restoration, preserved-mtime input change and revert, corrupt cache object detection (`cache verify` fails) with `cache-corrupt` fallback execution and correct output, relocated worktree cache reuse, and (for selected small variants) cross-machine restoration on a second Linux host with matching toolchain identity. Cache stores remain local under `.nift/task-cache/`; no external mutable deployment state is cached.
