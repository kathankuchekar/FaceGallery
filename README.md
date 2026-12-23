![FaceGallery. A local Windows photo library organized by the people in it.](docs/images/facegallery.svg)

<p align="center">
  <strong><a href="https://github.com/kathankuchekar/FaceGallery/releases/download/v0.2.3/FaceGallery_0.2.3_x64-setup.exe">Download for Windows x64</a></strong>
  &nbsp; · &nbsp; <a href="https://github.com/kathankuchekar/FaceGallery/releases/tag/v0.2.3">v0.2.3 prerelease</a>
  &nbsp; · &nbsp; <a href="#install-on-windows">Install</a>
  &nbsp; · &nbsp; <a href="#a-trip-in-16-photos">Photo tour</a>
  &nbsp; · &nbsp; <a href="#common-questions">FAQ</a>
  &nbsp; · &nbsp; <a href="https://github.com/kathankuchekar/FaceGallery/releases">Release notes</a>
  &nbsp; · &nbsp; <a href="#build-from-source">Build from source</a>
</p>

**FaceGallery** groups photos of the same person across folders and drives on your PC. Choose two people to find pictures of them together, or open one album to see every matching photo. The originals stay where you put them.

![FaceGallery Library showing a trip with four friends in a mixed grid of travel photos.](docs/images/library.png)

| Local by design | One library | You decide |
| --- | --- | --- |
| Face detection and matching run on your CPU. No account or cloud upload. | Add multiple folders, including nested ones. A shared path appears once in Library. | Name groups, check uncertain matches, merge or split albums and undo edits. |

## Install on Windows

**Windows 11 x64** · JPEG, PNG and WebP · No separate Python, Node.js or GPU setup

1. **[Download the installer](https://github.com/kathankuchekar/FaceGallery/releases/download/v0.2.3/FaceGallery_0.2.3_x64-setup.exe)** from [Releases](https://github.com/kathankuchekar/FaceGallery/releases/tag/v0.2.3). Choose the file ending in `x64-setup.exe`. The source archives are for developers.
2. **Run setup.** Choose a writable program folder. Setup includes the local service, both face models and an offline WebView2 installer.
3. **Open FaceGallery** from its shortcut. On first launch, check the proposed storage locations. You can put data and cache on another drive. Keep them outside your photo folders and the installation folder.
4. **Select Source Folders → Add Folder.** Choose a parent directory to include its subfolders. Watch **Indexing** for progress, then open **People**. You can browse while processing continues.

> [!IMPORTANT]
> This preview is unsigned. Windows may warn about an unknown publisher. Only run a copy you trust. Testing on a clean Windows machine is still pending.

<details>
<summary><strong>Verify the download in PowerShell</strong></summary>

Save the [checksum file](https://github.com/kathankuchekar/FaceGallery/releases/download/v0.2.3/FaceGallery_0.2.3_x64-setup.exe.sha256) beside the installer. Open PowerShell in that folder and run the following commands.

```powershell
$file = 'FaceGallery_0.2.3_x64-setup.exe'
$expected = ((Get-Content "$file.sha256" -Raw) -split '\s+')[0]
(Get-FileHash $file -Algorithm SHA256).Hash -eq $expected
```

Expect `True`. If it returns `False`, stop and download both files again. The checksum verifies the file contents. It cannot establish the publisher's identity.

</details>

<details>
<summary><strong>Upgrade an existing installation</strong></summary>

Wait for pending changes to finish. Use **Settings · Storage → Back up catalogue**, then quit FaceGallery, including the tray icon. Install into the existing program folder and leave application storage in place.

Version 0.2.3 reuses the 0.2.2 catalogue, group IDs, names, embeddings and corrections. Older catalogues may offer **Update library**, which verifies a backup before upgrading. If a storage drive is missing, reconnect it before continuing. See [common questions](#common-questions) for backups and moving storage.

</details>

## A trip in 16 photos

These screenshots use 16 generated travel portraits of four fictional friends. FaceGallery processed the photos in an isolated catalogue. It created the groups automatically. We supplied the names.

### 1. See what the detector found

Open a photo's **… → View Faces** menu. The box marks the face. Five landmarks locate the eyes, nose and corners of the mouth. **Align preview** shows the upright crop used for matching.

![The inspection window displays a face box, five landmarks and the aligned face preview.](docs/images/detection.png)

### 2. Browse the groups

FaceGallery grouped four photos each for Maya, Leo and Nina. It linked two to Kai and left two for review. The default minimum is three distinct photos. Naming Kai made his smaller group visible. Use **Show infrequent people** to find other small groups.

![People in light mode with four named groups and distinct photo counts.](docs/images/people.png)

### 3. Check the uncertain photos

In **Review**, compare each suggestion with the known appearances. Select only the faces you recognize, then choose **Confirm selected**. You can reject a suggestion, skip it or move a face to another group. Review decisions, renames and confirmed merges save in order while you keep working.

![Review shows the two suggestions for Kai alongside the photos already in his group.](docs/images/review.png)

### 4. See the result

After we confirmed **Flowers** and **Old Town**, Kai's album grew from two photos to four. Both photos now appear alongside **Rooftops** and **Beach**.

![Kai's album with all four photos after review.](docs/images/album.png)

For group photos, select people and choose **All together** for photos containing everyone or **Any selected** for photos containing at least one of them. Each album links to the original file.

<details>
<summary><strong>See all four groups after review</strong></summary>

![The People grid now shows four photos for each of Maya, Leo, Nina and Kai.](docs/images/people-after.png)

</details>

<details>
<summary><strong>Appearance, zoom and Windows shortcuts</strong></summary>

| Action | Control |
| --- | --- |
| Choose Light, Dark or System | Settings · Appearance |
| Resize photo or People cards | Ctrl + scroll, Ctrl + plus or Ctrl + minus |
| Reset the current grid | Ctrl + 0 |
| Open an original in its default app | Double-click a thumbnail |
| Locate or copy the original | **… → Show in File Explorer** or **Copy Image File**, then paste in Explorer |

</details>

## Common questions

<details>
<summary><strong>Can I fix a wrong match?</strong></summary>

Open the album and choose **Manage Faces**. Select the face and choose **Move to person** or **New person**. For a detection that is not a face, choose **Not a face**. You can restore it under **Review → Ignored**.

Wait for pending saves to finish before using **Undo**. Open **History** to check the order of edits. Undo starts with the most recent change.

</details>

<details>
<summary><strong>How do I move storage to another drive?</strong></summary>

In **Settings · Storage**, choose **Move all application storage** or **Choose another folder**. Check the destination, then select **Confirm move on next launch**. Quit completely, including the tray icon, and reopen with both drives connected. Verify the new paths, albums and backups before reclaiming space on the old drive.

</details>

<details>
<summary><strong>What does a catalogue backup include?</strong></summary>

**Settings · Storage → Back up catalogue** saves a verified snapshot in the data folder's `backups` directory. It includes saved face embeddings, names, groups, corrections and folder registrations. Keep a separate backup of your original photos. Clearing the image cache only removes generated previews.

</details>

<details>
<summary><strong>What if I disconnect a photo drive?</strong></summary>

Reconnect the drive and choose **Rescan Folder** to refresh availability. **Remove from Catalogue** detaches a source and leaves its originals on disk. Photos covered by another registered folder remain in the library.

</details>

## How matching works

```mermaid
flowchart LR
    F["Selected folders"] --> S["New or changed photos"]
    S --> D["YuNet detects faces"]
    D --> E["SFace encodes each aligned face"]
    E --> M{"Compare with saved groups"}
    M -->|Strong match| P["Person album"]
    M -->|Uncertain| R["Review"]
    R -->|Confirm| P
    M -->|New faces| G["Cluster similar faces"]
    G --> P
```

FaceGallery stores a 128-number representation of each face in SQLite. It compares compatible vectors with cosine similarity and clusters new faces in batches. Reopening an album reads saved matches. Adding another folder reuses results for unchanged photos, including photos with zero detected faces.

- **Privacy.** Originals stay read-only. The catalogue and its backups contain sensitive face data. They rely on your operating system's account and disk protections. FaceGallery adds no database encryption.
- **Storage.** Clearing previews preserves names, embeddings and corrections. **Settings · Storage** can move data, cache, scratch space and the WebView2 profile. Back up your original photos separately.
- **Accuracy.** Small faces, poor lighting, unusual angles and similar-looking people can cause missed or incorrect matches. Review shared photos before merging groups.

## Performance

An index for ordered gallery reads reduced the median time to fetch the first 50 records from **137.21 ms to 0.95 ms**. Deeper pages still take longer.

![Median backend gallery query times before and after indexing. Page 1 fell from 137.21 to 0.95 ms, page 500 from 149.72 to 13.50 ms and page 1000 from 158.06 to 21.89 ms.](docs/images/queries.svg)

*Windows 11 x64, Intel Core Ultra 5 125H, 50,000 synthetic records. Each bar shows the median of 20 database reads before and after the gallery index was added in v0.2.0. Timings exclude rendering and recognition.*

## Build from source

The desktop uses **React, TypeScript and Tauri 2**. A Rust process starts the packaged **Python 3.11** service and authenticates requests over loopback. FastAPI, OpenCV DNN, NumPy, scikit-learn and SQLite handle indexing and matching.

For development on Windows, install the Rust MSVC toolchain, C++ Build Tools, Windows SDK, WebView2, Node.js with npm and Python 3.11 with Tk. From a PowerShell session with repository access, run the following commands. The isolated development profile keeps test data separate from your installed catalogue.

```powershell
git clone https://github.com/kathankuchekar/FaceGallery.git
Set-Location FaceGallery
py -3.11 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.lock
backend/.venv/Scripts/python.exe scripts/verify_models.py --download
$env:FPM_DEV_HOME = Join-Path (Get-Location) '.cache/dev-home'
npm.cmd --prefix apps/desktop ci
npm.cmd --prefix apps/desktop run tauri -- dev
```

## License

FaceGallery's original code is available under the [MIT License](LICENSE). The models and dependencies have their own [third-party notices](THIRD_PARTY_NOTICES.md). Demo portraits are fictional and excluded from the installer.
