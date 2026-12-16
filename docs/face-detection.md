# On-demand face detection

Library offers **Detect Faces** on the photo menu. Once a result exists, **View Faces (N)** reads it from the persistent catalogue. Select a row to highlight its box. Confidence describes the detector's estimate for a face. It cannot establish identity. **Detect Faces Again** requests a new run for that photo. It also works when the previous count was zero.

## Persistence

Source scans index metadata only. Opening the app, viewing results, clearing thumbnails and adding an overlapping folder do not schedule inference. A saved result is current for the global photo ID, source byte count, modification time in nanoseconds and detector manifest hash. The original resolver also checks the live filesystem identity and current folder membership. If a file changes, rescan the source. A change that preserves file identity, size and timestamp can evade this check. In that case use explicit redetection.

A single worker accepts up to eight outstanding photo revisions. Requests for a pending revision coalesce. Pending work and recent errors live in memory. After interruption, retry manually. Successful runs include dimensions, timing, model and settings, count, rectangles, five ordered points and confidences. Replacing a result archives its prior run in the same SQLite transaction. Only one run per photo is active. Archived runs retain their face IDs and any assignments and currently accumulate until a future retention policy is defined. A failed retry leaves the previous run intact.

The inspector needs a readable original for the temporary 1600-pixel preview. It decodes this on demand, so viewing a large photo may take time even when inference is skipped. No inspection image is saved to disk by the backend. Cache clearing cannot remove detection data. Catalogue backups contain sensitive data and should be protected accordingly.

## Database versions

Fresh catalogues use v2. A v1 catalogue remains usable for browsing until the user chooses **Enable face detection** and **Back up and upgrade**. The service verifies a SQLite snapshot in the data directory's backups folder, applies schema_v2.sql in a transaction and checks integrity, foreign keys and catalogue identity before committing. On failure the transaction rolls back. Keep the verified backup with the matching settings. A v1 application cannot open a v2 database. Restoring an older snapshot would lose subsequent catalogue changes.

## Model and geometry

The [manifest](../backend/models/manifest.json) pins the [YuNet directory](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet). Its README covers all files there under the [MIT license](../backend/models/YuNet-LICENSE.txt). Preserve the notice with any distributed weights. The download command verifies byte length and the upstream Git LFS SHA-256 before replacement. Runtime verifies again on detector initialization and never downloads weights. The development model resides in backend/models alongside the manifest. Packaging remains a later milestone.

Use Python 3.11 and the locked headless OpenCV wheel. Run `backend/.venv/Scripts/python.exe scripts/verify_models.py` from the repository root for an offline CPU smoke test. The detector follows [OpenCV's FaceDetectorYN example](https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html). OpenCV decodes BGR bytes, then the app applies EXIF orientation exactly once. A 60 MP input cap limits decoding memory. Resizing preserves aspect ratio, with a 1600-pixel longest edge and no upscaling. The network input size matches the resized image. Scale axes independently back to full-size upright pixel coordinates. The SVG uses those dimensions. Landmarks retain YuNet order, right eye, left eye, nose, right and left mouth corners.

The manifest parameters are initial engineering defaults. Score is 0.8, duplicate suppression threshold is 0.3 and top K is 5000. Editing the manifest requires restarting the service and invalidates reuse for the previous version. It does not automatically reprocess anything.

## Local smoke evaluation

### Empty-result retry

If the normal pass returns no valid faces, YuNet retries with the long edge capped at 640 and 320 pixels, using upright, upside-down and both sideways views in memory. It skips duplicate sizes, keeps the original score threshold, and selects one pass by strongest score with a 0.03 preference for upright. The service maps boxes and landmarks back to the displayed coordinate system. This adds latency for empty scenes and can introduce false positives. A successful normal pass skips retries, so partially missed groups are outside this fix.

The retry policy is recorded in new run manifests. Existing results, including zero counts, stay valid. After restarting the application, open **View Faces (0)** and choose **Detect Faces Again** for each previously missed photo. No reindex or cache clearing is required.

On December 14, 2026 the CPU test used public sample files from [scikit-image](https://github.com/scikit-image/scikit-image/blob/v0.22.0/skimage/data/astronaut.png), [Matplotlib](https://github.com/matplotlib/matplotlib/blob/v3.9.0/lib/matplotlib/mpl-data/sample_data/grace_hopper.jpg) and [OpenCV](https://github.com/opencv/opencv/blob/4.x/samples/data/messi5.jpg). Images and generated variants remain outside Git. Times are medians of three warm decode-and-detect calls, excluding startup, UI and database writes.

| Sample | Expected | Found | ms |
|---|---:|---:|---:|
| Astronaut | 1 | 1 | 44 |
| Dimmed to 22% brightness | 1 | 1 | 38 |
| Four scales in a 4800 × 3200 composite | 4 | 3 | 390 |
| Solid color | 0 | 0 | 37 |
| Football foreground face | 1 | 1 | 13 |
| Two portraits together | 2 | 2 | 80 |
| Lower face obscured | 1 | 1 | 38 |
| Portrait | 1 | 1 | 25 |
| Rotated with EXIF | 1 | 1 | 29 |

The smallest composite face (roughly 22 source pixels wide) was missed. Limits of 2400 and 4800 and a separate eight-tile trial each yielded four detections. Tiles used nonoverlapping boundaries with faces away from edges. Production tiling would require overlap and duplicate suppression. The default remains 1600. These are small, correlated smoke samples. They cannot estimate general accuracy or substitute for labeled groups, full profiles, blur, lighting variation and false-positive testing on representative collections.
