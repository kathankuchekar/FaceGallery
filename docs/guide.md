# Using FaceGallery

[Back to FaceGallery](../README.md)

## People and Review saves

**Save name** and **Merge people** close the editor immediately after submission. You can continue naming other people while FaceGallery saves the changes. The merge preview checks for shared photos before confirmation. See [People and manual corrections](people-management.md) for recovery and Undo.

### Review

Choose **Select this set**, check the faces and choose **Confirm selected**, **Different person** or **Skip**. You can work on another card immediately. FaceGallery saves each set in order and keeps the correction history for Undo. If a save fails, return to Review to retry or dismiss the error and reassess the suggestions. Wait for pending saves to finish before backing up or switching computers.

For a reinstall, quit FaceGallery and preserve the data folder and the per-user bootstrap configuration. The SQLite backup includes embeddings, people, suggestions, corrections and source registrations. Keep the original photo folders separately. The backup excludes originals, storage configuration and regenerable caches.

## Appearance and navigation

Open **Settings · Appearance** to choose Light (default), Dark or System. System follows changes to the Windows color scheme. Photo size applies to Library and albums. Portrait size applies to People and face management. Each setting is saved in the catalogue and follows a verified data move.

Hold **Ctrl** and scroll, or press **Ctrl +** or **Ctrl −** in a grid to adjust thumbnail size from 50% to 200%. Click the percentage or press **Ctrl 0** to reset the active grid. Ordinary scrolling leaves zoom unchanged. The People page displays up to 48 groups at a time. Larger face previews regenerate on demand from available originals without repeating face detection or matching.

A new or current catalogue opens without an upgrade prompt. For older catalogues, choose **Update library** to back up and update, or **Later** to defer. The button remains in Library and the dialog can appear again on the next launch until the upgrade succeeds.

## Automatic indexing

Automatic indexing is enabled on fresh catalogues. Adding a folder now discovers photos, detects faces and updates People automatically. Watch **Indexing** for progress and use **Settings · Indexing** to change startup, monitoring, performance and tray behavior. Windows sign-in launch and tray mode are off by default.

See [automatic processing and recovery](indexing.md) for job controls, low-space behavior and testing.

## Smarter review

Open **Review** to confirm similar appearances together or check possible duplicates. In **Settings · Recognition**, analyze pending matches before deciding whether to apply them. Automatic resolution of pending suggestions is off by default. See [recognition settings and safeguards](recognition.md).

## Use the catalogue

1. Open **Source Folders → Add Folder** and select a directory. The app queues a recursive scan of this source. **Indexing** shows the latest scan per source and the count of new or changed files.
2. Open **Library** and scroll to load more results. To check overlap, add a subdirectory of the first source. Shared photos appear once. **Rescan Folder** refreshes metadata. An incomplete scan preserves earlier entries, and a missing original can remain visible as unavailable.
3. **Remove from Catalogue** asks for confirmation and detaches the source. Files stay on disk. Photos with another registered source stay visible, and historical photo and face IDs are retained.
4. In **Settings · Storage**, select **Back up catalogue** to save a verified SQLite snapshot under the selected data directory's `backups` folder. Use **Move all application storage** for the recommended folder or **Choose another folder** to select a parent. Confirm, quit completely and reopen. See [storage migration and cleanup](storage.md).

The current catalogue records metadata without copying originals. Scans skip linked directories, application storage, and unsupported formats. Interrupted work resumes by default. A paused job waits for you to resume it.

## Detect faces and save embeddings

On a photo in Library, open **… → View Faces** to inspect a saved result or **Detect Faces** to process an unindexed photo. For an older catalogue, read the **Update library** prompt before proceeding.

On a current catalogue, new detections automatically save SFace embeddings locally. For existing detections, open **View Faces → Generate missing**. Choose a face and **Align preview** to inspect the upright crop. See [embedding storage, privacy and tests](face-embeddings.md). Manual controls remain available alongside automatic processing.

## Find people across folders

Automatic indexing groups new faces. Use **People → Find People** to process any pending embeddings manually. The default **Minimum photos per person** is three distinct photographs. Press Enter after editing the minimum. **Show infrequent people** temporarily reveals smaller groups. Named and manually confirmed people remain visible below the minimum. Select a group to see its photos. A photo with two people appears once in each album. **Review** lets you confirm, reject or skip uncertain suggestions. See [matching behavior](facial-matching.md) and [evaluation results](evaluation.md).

Use **Manage Faces** inside an album to move, split, remove or ignore individual faces. Select multiple people to see photos of everyone together, any of them, or preview a merge. See [editing, undo and redetection](people-management.md).

New sources are processed in the background by default. Find People remains available to match pending embeddings. Viewing saved groups does not rerun the models.

**View Faces (N)** reads the saved result, including zero, after restart or cache clearing. Toggle landmarks, boxes and confidence or select a face to highlight it. Only **Detect Faces Again** forces another run for an unchanged photo. The original must be available for the inspection preview. Detection runs on your CPU and does not identify people or scan the library for matches. See [detection and evaluation notes](face-detection.md).

## Browse and copy photos on Windows

Double-click a thumbnail or use its **… → Open Original Photo** menu item to launch the default image app. **Show in File Explorer** selects the original. **Copy Image File** replaces the clipboard with a Windows file list. Navigate to a destination in Explorer and press Ctrl+V to create a copy. The source must remain available until paste completes.

In **Settings · Storage**, set the preview budget in MiB (default 512), clear generated previews, or choose another cache parent. The budget applies to JPEG payloads; SQLite metadata and filesystem overhead also use space. The app evicts least recently used previews first. The unified move copies the preview cache alongside data, scratch and WebView2. Advanced storage settings can move one category independently. Previews regenerate on demand with EXIF orientation applied and a maximum edge of 384 pixels.
