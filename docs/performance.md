# FaceGallery performance

## 0.2.1 Review

Run `backend/.venv/Scripts/python.exe -B scripts/benchmark_review.py` to build a disposable catalogue of 10,000 synthetic photos, 500 people and 1,000 suggestions. Each of eight iterations reads the first page and confirms two suggestions for one person. These local backend medians exclude the background queue, rendering and inference.

| Operation | 0.2.0 | 0.2.1 |
| --- | ---: | ---: |
| Read Review page | 492.49 ms | 127.98 ms |
| Apply two decisions together | 92.00 ms | 41.63 ms |

Separately, the production React bundle in headless Edge accepted the next confirmation after 60 ms with a simulated 300 ms submission delay. This checks that the next card remains usable. Actual save times depend on the catalogue, indexing and disk activity.

## 0.2.0 baseline and method

Reference machine running Windows 11 x64 with an Intel Core Ultra 5 125H. The service used Python 3.11, CPU OpenCV and the same YuNet and SFace weights for both versions. The comparison starts at Milestone 9.3 (`7cfd458`). These are local engineering measurements. Competing builds, filesystem cache and power state can change the timings. No private filenames or biometric data are needed to reproduce the test methods.

| Workload | 9.3 median / p95 | 0.2.0 median / p95 |
| --- | --- | --- |
| 50,000 synthetic photos, first 50 | 137.21 / 172.16 ms | 0.95 / 1.60 ms |
| Same, page 500 | 149.72 / 172.87 ms | 13.50 / 27.46 ms |
| Same, page 1,000 | 158.06 / 180.68 ms | 21.89 / 29.19 ms |

Each page was queried 20 times in the backend. The gallery index supports ordered reads with source membership checks. Deep pages still pay for skipped rows. These timings exclude WebView rendering.

On an authorized read-only photo collection with disposable catalogues, median generation time for the first page of thumbnails decreased from 100.18 to 77.47 ms per photo. Cached reads decreased from 12.08 to 6.00 ms. Decoding now runs outside the catalogue lock with at most two renders. Before saving, the service checks the original, face state, storage and cache generation again. Repeated cache hits throttle timestamp updates to once per minute.

Balanced used 349.91 process CPU seconds versus 979.14 before. Wall time **increased** from 189.58 to 218.72 seconds, or 147 to 127 completed photos per minute and 190 to 164 faces per minute. The benchmark directly steps the worker, excluding its normal sleep. Both passes produced equal counts of successful detections, embeddings, groups, suggestions and errors. One file could not be decoded. Equal totals alone cannot establish matching accuracy. The public labeled replay retained 37 original, 30 Balanced and 21 second-pass suggestions across five arrival orders with no observed mixed groups. See [evaluation](evaluation.md).

## CPU modes

The same 84 small public portraits produced 84 detections, 84 embeddings, 21 groups, three candidates and zero failures per run. Direct worker steps exclude the mode-specific delay between jobs. These small inputs do not predict full-resolution throughput.

| Mode | OpenCV threads | Wall seconds | CPU seconds |
| --- | --- | --- | --- |
| Eco | 1 | 10.67 | 9.00 |
| Balanced | 3 | 10.63 | 13.14 |
| Performance | 6 | 9.99 | 16.09 |

The Balanced directory query took 0.53 ms median and 0.68 ms p95. The first album query took 1.74 ms median and 2.15 ms p95. Use `--mode Eco`, `--mode Balanced` or `--mode Performance` with the source benchmark.

## Stress tests

- Scanning and queueing tiny generated files took 7.19 s at 5,000 and 12.30 s at 10,000 when growing the collection from 1,000 and 5,000 respectively. The slowest sampled gallery reads were 48 and 236 ms. An earlier run growing directly from 1,000 to 10,000 took 45.55 s. A rescan reused all 10,000 synthetic completed results with zero inference.
- Comparing 256 new vectors to 100,000 synthetic representatives took 1.33 s with one per group and 0.51 s with eight per group. The respective temporary Python-traced peaks were 3.45 and 11.28 MiB. These exclude the input vectors, native allocations and desktop processes.
- The packaged service before the Unicode loader fix signaled ready in 2.61 and 2.43 seconds in a two-launch test. This excludes setup, the desktop and time to an interactive Library.

## Installed build

The corrected per-user installation took 24.89 s with WebView2 already available. The title appeared after 0.81 s on a subsequent launch with a migrated sample catalogue. A title appearing does not establish time to an interactive Library. The installed backend acknowledged Pause in 7 ms on a fresh 84-photo run.

Eight desktop, service and WebView2 processes used 1.15% CPU averaged across the machine over a 15.1 s interval starting 14.4 s after launch. Summed working sets rose from 596.7 to 703.5 MiB, above the 500 MiB target. These samples include shared pages and possible startup work. They do not establish steady-state private memory, peak indexing usage or a memory leak.

## Repeat

Run from the checkout root after [development setup](development.md). Set `OPENBLAS_NUM_THREADS` to 1 in the test shell. Run `backend/.venv/Scripts/python.exe` with each script below.

- `scripts/benchmark_application.py` creates a 50,000-row disposable catalogue. Supply `--source <approved-folder>` instead for real thumbnails, indexing and albums. Choose only a read-only test source outside the working directory.
- `scripts/benchmark_indexing.py` exercises scan, queue creation and reuse. It creates temporary 32-pixel images.
- `scripts/benchmark_matching.py` isolates the comparison operation. Use `scripts/evaluate_matching.py` and `scripts/evaluate_incremental.py` to check quality.

The [release gates](release-checklist.md) track remaining full-window, power, storage and clean-system measurements. No FPS or end-to-end startup guarantee follows from database latency.
