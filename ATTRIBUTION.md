# Attribution and licence

This is an unofficial Nift Labs experimental migration created for Operation Imagineering. It is not affiliated with, authorised by, sponsored by or endorsed by Pixar OpenUSD or any related company or foundation.

## Upstream project

- Repository: https://github.com/PixarAnimationStudios/OpenUSD
- Pinned revision: `c90657089762f2031ee24a0f253b545c18c53840`
- Documentation/release: 27.02
- Stack: Sphinx user guides + Doxygen C++ API reference
- Pipeline: Sphinx (RTD guides) + Doxygen (structured C++ extraction) -> normalised route JSON -> Nift templates
- Licence summary: TOST-1.0 upstream; experiment tooling Apache-2.0

## Source and content notices

- Source: C++ headers plus Sphinx user guides and Doxygen configuration @ OpenUSD commit c90657089762f2031ee24a0f253b545c18c53840
- Licence: Tomorrow Open Source Technology License 1.0 (TOST-1.0), a modified Apache-2.0 licence
- DoxygenAwesome CSS is MIT-licensed; Sphinx/RTD theme assets retain their licences.

## Experiment material

Original migration preparation scripts, Nift templates, client CSS/JS, verification harnesses and benchmark tooling are licensed under Apache-2.0 (`LICENSE`). Upstream documentation, code comments, images, logos and generated API text remain the work of their respective authors and are reproduced only where upstream licensing permits. Where redistribution rights are unclear, upstream content is excluded from the published repository and reconstructed locally from the pinned source.

The migration variant is **agent-optimised**. Measurements and verification are specific to the pinned revisions and the single test host recorded in the evidence files. No upstream maintainers were contacted.
