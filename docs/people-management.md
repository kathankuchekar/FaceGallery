# People and manual corrections

Open **Library → Enable smarter review → Back up and upgrade** for v6. Earlier versions show **Enable automatic indexing**. The app verifies the backup in persistent data and checks SQLite integrity and foreign keys before committing schema v7. Use the backup with an older build. A new catalogue starts at v7. See [grouped review and duplicate suggestions](recognition.md).

## Browsing

The directory spans all registered sources. Search by display name or #ID, sort by photo count, name or newest ID, and filter by naming status. **Show infrequent people** reveals smaller automatic groups. Three distinct photos is the default. Named or confirmed groups can appear sooner.

- Open an album to see each photo once. Select multiple people with the checkboxes, then choose **All together** for their intersection or **Any selected** for their combined photos. Neither option changes assignments.
- Choose **Rename** or **Add name**. Duplicate names are allowed and the ID distinguishes them. A blank rename restores the generated label.
- **Merge people** previews the current distinct photo count and warns about shared photos. Check these carefully. Choose the surviving ID and optionally give it a name. A blank merge name keeps the survivor’s existing name. Merging confirms memberships, including historical assignments on disconnected sources. Retired IDs and names remain in SQLite.
- In **Manage Faces**, select individual faces on one page. **New person** splits them into a separate group. **Move to person** assigns them to an existing group. **Set cover** chooses the directory portrait independently of matching. **Remove** leaves faces unassigned until manually assigned.
- **Not a face** hides a detection from albums and matching. **Review → Ignored → Restore** returns it to Unassigned. Undo restores the previous assignment. The photo inspector can still show raw detections.
- **Review → Unassigned** includes compatible embeddings awaiting matching, rejected suggestions, removed faces and uncertain redetections. Assign them manually or create a person. Unprocessed photos still require detection.

## Persistence and recovery

Edits go through the authenticated local API using catalogue IDs. Each edit commits its metadata and change log together. History shows the latest 50 outstanding edits. Undo works newest first, even after restart. Undo can stop if an affected row or detection has changed, or a new dependency would be lost. In that case the entire undo rolls back. Review the current assignments before making another correction. There is no redo. The log contains sensitive information including names and IDs. It lives in the catalogue and its backups. Clearing thumbnails leaves it intact.

Forced redetection archives old face IDs. For protected assignments, the app compares file size and modification time, then checks face box overlap against the last nonempty run. It requires at least 80% intersection over union with no competing match at 35% or above. This is a heuristic. Changed or ambiguous matches stay out of automatic matching for manual review. A missed detection has no current face to display. Its previous records remain archived. Reopening an album uses saved results.

## Verification

Use a disposable catalogue with two known people and one shared photo. Check the default visibility threshold, rename, test both combined filters and try a merge. Undo after restart and confirm both IDs and album counts. Split one face, move it back, ignore it and restore it. Run Find People to check that removed faces stay unassigned. Keep original files read-only.
