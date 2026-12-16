# Application storage

In this development build the recommended parent is the Git-ignored `local-data` folder at the root of the checkout. Initial setup suggests it when writable and space is available. The app still needs this folder if you clean or replace the checkout. Keep independent backups and relocate your data first. The folder containing desktop.exe is a build output and must stay separate.

## Move existing storage

1. Open **Settings · Storage**. Choose **Move all application storage** for the displayed recommendation or **Choose another folder** for a dedicated writable local parent. The app creates Data, ImageCache, Scratch and WebView2 under that parent. A destination child already in use by this catalogue stays where it is. Other existing children with these names block the move.
2. Check the path and select **Confirm move on next launch**. You can cancel the scheduled move until you quit. For a single category use **Advanced storage settings**.
3. Quit fully. If tray mode is enabled, choose **Quit** from the tray icon menu. Reopen the app with both drives available. The copy happens before the window opens, so large profiles and databases can delay startup.
4. Check the status and all four paths in Storage. Check People, names, album counts and previews. Confirm your backups are available. Photo source folders are unchanged.
5. When ready, use **Reclaim space** for each previous location and confirm the permanent deletion. Keep recovery copies as long as needed. This removes the selected old copy, including backups in a retired Data directory. Clear cache separately removes only generated previews from the active cache.

## Recovery and safety

The service records a small pending request alongside the startup pointer. The next launch holds the catalogue lock before opening WebView2 or starting workers. It rechecks the selected directory identity, storage and source boundaries and available space. It copies files, compares SHA-256 hashes, snapshots SQLite through its backup API, compares records and schema version, and checks integrity, catalogue identity and foreign keys. The atomic switch updates the bootstrap pointer for a data move or settings for an independent cache, scratch or WebView2 move.

If verification fails before activation, the prior storage remains authoritative. Inspect Storage for the error. A failed or interrupted copy can leave partial folders on the chosen drive. Use a fresh destination for another attempt. Do not overwrite an old catalogue. An unavailable active drive needs to be reconnected. The app does not silently create an empty replacement.

Cleanup is limited to verified copies from this migration feature. It rejects links, changed contents, unrecognized files and overlap with active storage or photo sources. In particular, a nonempty retired scratch directory may require manual inspection. Earlier manual or legacy moves have no cleanup receipt. Never delete the application's whole AppData directory.

## System drive

Bulk files follow the chosen locations. The backend uses Scratch for TEMP, TMP and TMPDIR. The Windows profile can still hold the small bootstrap, locks, optional sign-in registration, OS diagnostics, shared WebView2 runtime and update files. App storage controls do not relocate system components, developer tools, build outputs or dependency caches.
