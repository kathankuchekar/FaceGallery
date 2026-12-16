# Matching evaluation · December 15, 2026

## Local validation data

Credit to AT&T Laboratories Cambridge and Olivetti Research Laboratory for [The Database of Faces](https://www.cst.cam.ac.uk/research/dtg/attarchive/facedatabase.html). For local evaluation place the [archive](https://www.cl.cam.ac.uk/Research/DTG/attarchive/pub/data/att_faces.zip) at `.cache/att_faces.zip`. The evaluation script verifies SHA-256 before decoding. Images, archive and embeddings are excluded from Git and distribution.

From the repository root, with the locked environment and verified YuNet and SFace weights installed, run

```powershell
backend/.venv/Scripts/python.exe scripts/evaluate_matching.py
backend/.venv/Scripts/python.exe scripts/evaluate_incremental.py
$env:OPENBLAS_NUM_THREADS = '1'
backend/.venv/Scripts/python.exe scripts/benchmark_matching.py
```

YuNet detected one face per sample in all 400 grayscale portraits. The first 20 identities were used to choose a starting cosine threshold. The other 20 identities were reserved for evaluation. Each split contains 900 genuine and 19,000 different-person pairs. The calibration rule adds 0.05 to the maximum negative score and rounds up to hundredths. This gave 0.51. The evaluation script checks that the configured threshold agrees.

| Split | Genuine median | Highest impostor | False matches | Missed genuine | Precision | Recall |
|---|---:|---:|---:|---:|---:|---:|
| Calibration | 0.8311 | 0.4519 | 0 | 13 | 100% | 98.56% |
| Held out | 0.8320 | 0.3626 | 0 | 24 | 100% | 97.33% |

Held-out observed false match rate was 0/19,000 and false non-match rate was 24/900 (2.67%). Pairs share subjects and images. The measurements do not establish zero risk. The collection contains controlled, largely frontal portraits with limited variation. Test separate labeled examples with relatives, children, aging, tiny faces, group events and substantial changes in pose and lighting before generalizing.

Complete linkage yielded 22 and 23 groups for the calibration and held-out sets respectively. Average linkage yielded 21 in each. No cluster mixed labels in either trial. Complete linkage trades extra fragmentation for a stricter within-group bound. These single-batch experiments do not measure the error rate of incremental representative matching. Same-photo conflicts, review decisions, hidden group promotion, overlaps and restarts have separate functional tests.

## Synthetic scaling check

256 new normalized vectors were compared with a synthetic index of one representative per group using one OpenBLAS thread. The measured temporary traced allocation excludes the prebuilt index, interpreter, SQLite, native library workspaces and OS memory. It is not total process RAM.

| Representatives | Time in seconds | Temporary peak MiB |
|---:|---:|---:|
| 1,000 | 0.015 | 2.61 |
| 10,000 | 0.137 | 2.76 |
| 100,000 | 1.155 | 3.45 |

At three representatives per group a comparison block holds up to 256 by 1,536 scores. Schema 7 allows up to 256 by 8,192 at 16 representatives per group. Initial clustering uses at most 256 by 256 distances. Catalogue snapshots, group IDs, representative vectors and membership sets grow with collection size. Each batch rereads current membership. Total work can still be large for many unrelated faces. End-to-end large-library benchmarks are outstanding.

## Milestone 9.2 incremental replay

The incremental script shuffles the same 200 held-out portraits in five orders with seeds 0 through 4. Each run starts empty, processes up to 24 portraits per batch and counts individual suggestions before grouping the review cards. The combined variant makes one final pass over pending suggestions.

| Variant | Pending by seed | Total | Groups containing multiple identities |
|---|---|---:|---:|
| Original three references | 7, 7, 9, 6, 8 | 37 | 0 |
| Adaptive references, conservative | 6, 7, 8, 9, 8 | 38 | 0 |
| Balanced | 6, 7, 6, 5, 6 | 30 | 0 |
| Balanced plus second pass | 5, 6, 5, 0, 5 | 21 | 0 |

Each run produced 20 groups. Balanced reduced pending suggestions by 19% and the second pass resolved nine more, a combined reduction of 43% from baseline. The more demanding target of halving reviews remains unproven. Reference selection alone slightly increased suggestions. The repeated orders are correlated. They test arrival sensitivity on a small portrait collection with one face per photo. The replay uses normalized vectors with uniform quality and no manual confirmations. It does not measure the live impact of image quality, similar relatives, group photos, visibility filters or user corrections. The second pass remains optional. See [recognition settings](recognition.md).
