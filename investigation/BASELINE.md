# Baseline

- Upstream project: Pixar OpenUSD
- Upstream repo/commit: https://github.com/PixarAnimationStudios/OpenUSD @ `c90657089762f2031ee24a0f253b545c18c53840`
- Version: 27.02
- Upstream architecture: Sphinx user guides + Doxygen C++ API reference
- Complete upstream pipeline: Sphinx (RTD guides) + Doxygen (structured C++ extraction) -> normalised route JSON -> Nift templates
- Licences: TOST-1.0 upstream; experiment tooling Apache-2.0
- Verification: see `../verification/` and `../benchmarks/results.json`.
- Baseline was frozen as source revision + lockfiles/tool versions + measured build commands; generated upstream output is kept on the benchmark host only and summarised in `README.md` and evidence files.
