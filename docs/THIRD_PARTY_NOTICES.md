# Third-party notices and license review

This file records direct runtime dependencies used by the standalone engine. It is not a substitute for reviewing exact distribution artifacts and transitive dependency notices before commercial release.

| Dependency | Usage | License record | Distribution follow-up |
|---|---|---|---|
| Pillow | PNG/JPEG decoding, EXIF normalization, raster output | Existing dependency; exact installed distribution metadata must be checked at release | Preserve its license and notices in packaged distributions |
| NumPy | Raster arrays, Lab math, deterministic clustering | Existing dependency; BSD-family licensing recorded in prior research; verify exact bundled notices at release | Preserve required notices for the selected wheel/build |
| Shapely `>=2.0,<3` | Validity, repair, simplification, spatial index, geometric measurements | BSD 3-Clause; official docs: https://shapely.readthedocs.io/en/latest/ | Include license text and notices when distributing |
| GEOS | Native geometry library used by Shapely | LGPL; official project license page: https://libgeos.org/ | Inspect whether the chosen Shapely wheel bundles GEOS and satisfy applicable LGPL notice/source/relinking terms for the distribution model |

Phase 3 adds Shapely as the only new runtime dependency. It does not add OpenCV, SciPy, scikit-image, a third-party embroidery engine, a paid API, or a hosted service. The pixel edge tracer, coordinate conventions, raster reconstruction, quality policy, and all stitch planning remain project-owned. This is an engineering record, not legal advice; obtain a distribution-specific license review before shipping commercial binaries.

Phase 5 adds no runtime dependency. It reuses Pillow, NumPy, and Shapely/GEOS already declared for raster work and planar geometry. Shapely `intersection`, `covers`, and STRtree support polygon intervals, containment, and candidate crossing checks; the skeleton graph, cross-section policy, rail correspondence, stitch sequence, and acceptance rules remain project code. The existing Shapely/GEOS commercial-distribution review remains applicable.

## Phase 9

Phase 9 adds no production dependency. The optional benchmark uses pyembroidery 1.5.1 (MIT) as an external reader. Its source and package are excluded from distribution. The DST implementation is project-owned. Public technical notes and the Tajima manual are referenced in DST_FORMAT_SPECIFICATION.md.

## Phase 10 simulation

Simulation reuses Pillow and Shapely. The shipped viewer uses browser Canvas and project-owned TypeScript with no runtime JavaScript dependency or third-party fabric assets. Development measurements used Playwright (Apache-2.0), Chromium (BSD and bundled third-party licenses), and Node type stripping. Browser binaries and development tool packages are excluded from the archives.

## Phase 11 backend

The backend pins direct dependencies in services/api/requirements.txt. FastAPI, Pydantic, pydantic-settings, SQLAlchemy, Alembic, PyJWT and redis-py use MIT terms. Celery, Uvicorn and HTTPX use BSD-family terms. Packaging, which Celery needs to reach Redis, offers Apache-2.0 or BSD-2-Clause. Psycopg uses LGPL terms. Check libpq, OpenSSL and bundled binary wheel notices before redistribution. Cryptography offers Apache-2.0 or BSD options. PostgreSQL and Redis 7.2 run as separate local development services under the PostgreSQL and BSD-family licenses respectively. Recheck exact image contents and any server version change before deployment.

Test tools include pytest (MIT), psutil (BSD), Ruff and mypy (MIT). Local measurement used PostgreSQL and Redis binaries supplied separately through pgserver and redislite, Chromium with Playwright and Swagger UI (Apache-2.0). Their executables and third-party JS bundles are excluded from the project ZIP. No additional embroidery engine is used. This inventory does not replace a release-specific dependency review.

## Phase 12 Studio

The npm lockfile records resolved versions and license declarations. Next.js, React, React DOM, TanStack Query, Zustand, React Hook Form, Zod, Supabase JS and Tailwind use MIT. Lucide React uses ISC with inherited icon notices. Fontsource Inter and Manrope use OFL-1.1. TypeScript and Playwright use Apache-2.0. Vitest, jsdom and Testing Library use MIT. axe-core uses MPL-2.0. Preserve upstream notices when redistributing built assets. Review the locked dependency tree for changes before distribution. No hosted digitizing service is required.

## Phase 12.1

The evaluation pack redistributes raster derivatives from Lucide 0.577.0 under the complete ISC and MIT notices in datasets/evaluation/LUCIDE-LICENSE.txt. The new runtime lock uses Pillow 13.0.0 and PyJWT 2.15.0. pip-audit, detect-secrets, tree-sitter, jsonschema and CairoSVG are verification or preparation tools outside the deployed application.

## Phase 12.3

The local shell builds with the existing TypeScript compiler under Apache 2.0. The Windows CLI dependency Colorama 0.4.6 uses BSD-3-Clause. The 24 Lucide 0.577.0 raster derivatives retain the ISC and MIT notices in datasets/phase12_3/LUCIDE-LICENSE.txt. The setup downloads third-party packages separately.

Phase 12.4 includes 12 rendered DejaVu Sans pictographs in datasets/phase12_4. The manifest identifies code points, the source font hash and image hashes. See LICENSE.txt there for the Bitstream Vera notice and DejaVu terms. No font binary or expert embroidery label is distributed.


## Phase 12.5

Liberation Sans Bold rendered twelve isolated evaluation glyphs. The source package notice and SIL OFL 1.1 terms are retained in datasets/phase12_5/LICENSE.txt. No font binary or new runtime dependency is included.

## Optional Phase 13.1 generation lab

See MODEL_LICENSES.md for the separate PyTorch and Hugging Face environment. No weights or GPU packages are part of ordinary Studio setup. Lab dependencies must be installed separately after license review.

## Supplemental release artwork

See [artwork provenance and CC BY 4.0 attribution](../datasets/release_candidates/RIGHTS.md) for four Twemoji-derived examples. Inkscape was used offline for rasterization. No runtime dependency was added.

## Complex artwork set

`datasets/complex_artwork` holds 20 pictures by other people: 16 under CC0 1.0 from the Smithsonian (Cooper Hewitt) and the Cleveland Museum of Art, and 4 in the public domain from Wikimedia Commons. See [sources, artists, licenses and hashes](../datasets/complex_artwork/RIGHTS.md). The museums do not endorse this project. No runtime dependency was added.

## Optional foreground study

MODEL_LICENSES.md lists BiRefNet lite, SAM 2.1 tiny and ONNX Runtime. They are used by a study script only. No runtime dependency was added.

## Container images of the private host

`compose.private.yaml` names images that Docker loads from their publishers. The project contains and distributes none of them.

* `caddy:2-alpine`, the HTTPS gateway: Apache License 2.0.
* `postgres:16-alpine`: PostgreSQL License.
* `redis:7.2-alpine`: BSD 3-Clause. This is the last series under that license, so the version is fixed.
