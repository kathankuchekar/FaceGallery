# Smarter review

## First use

On a catalogue with automatic indexing, choose **Library → Enable smarter review → Back up and upgrade**. Earlier catalogues show **Enable automatic indexing**. The upgrade verifies a backup in persistent storage and installs schema 7. Keep that backup if you might return to an older release. New catalogues already use schema 7.

The upgrade preserves existing groups and decisions. It requires no repeat detection or embedding generation. Review uses the saved face vectors. Displaying a missing thumbnail can still read the original to regenerate a preview.

## Work through existing suggestions

1. Open **Review**. The counter measures suggestions, so eight nearby faces on one card still count as eight. Each page holds up to 24 suggestions. Cards combine similar faces from distinct photos proposed for the same person. The known examples at the top are for comparison.
2. Use **Open photo** for context. Select individual faces or **Select this set**, then deselect exceptions. Confirm only the ones you recognize. **Different person** rejects the suggestion and leaves the face unassigned. **Move elsewhere** lets you choose another group. **Skip** keeps the suggestion for later and excludes it from automatic resolution.
3. Check **Duplicates** for groups that might belong together. **Compare and merge** requires a manual decision. **Keep separate** suppresses repeat suggestions for that pair, including after one group merges into another. The app never merges two existing groups automatically.
4. Use **Undo** beside **History** in People or Review to reverse the most recent change. Each selection is one transaction. See [undo limits](people-management.md).

To check many pending matches, choose **Settings · Recognition → Analyze existing matches**. Analysis uses visible groups and summarizes why suggestions qualify or remain pending. It shows up to 24 proposed matches. **Back up and apply** acts on the entire eligible count, including any beyond the preview. Use Review instead for individual control. A changed proposal requires a new analysis. Applying saves a verified backup and one undo entry.

## How new photos are handled

Balanced is the default. The earlier rule could send a match to Review because just one early reference looked different. The new rule also accepts a face when two different examples provide strong support, the whole group gives reasonable support and the next person is well behind. Conservative requires agreement across the selected references. Both modes still allow uncertain suggestions. Queue size depends on how many faces are ambiguous and how many people become visible as new photos arrive.

By default the app favors confirmed and clear examples. Confirming an appearance helps future comparisons without retraining a model. Other switches control grouping, score ordering within each person, and duplicate suggestions. Changing preferences leaves completed matches in place.

Automatic resolution of pending suggestions starts **off**. When enabled, new matching work or a qualifying edit such as confirming a face schedules a check when the worker is idle. This uses the same eligibility rules as analysis, writes an undo entry and does not make a backup on each pass. Undo cancels a scheduled check. Future evidence can make an undone suggestion eligible again. Skip or reject to leave it out.

## Implementation and limits

- The matching version is `sface-consensus-v2`. Each group supplies up to 3, 5, 8, 12 or 16 examples as membership passes 3, 10, 30 and 100. The query shortlists up to 48 eligible members per group plus members needed for same-photo exclusions. A photo contributes at most one example. Cosine similarity above 0.975 to a chosen reference discounts near-duplicate frames.
- Quality ranking uses face size and detection confidence. New embeddings can also store a scalar from sharpness, exposure, cropping and landmark geometry while the photo is already decoded. Older faces use a neutral value for that component.
- Balanced adds a route requiring cosine scores of at least 0.66 and 0.59, mean at least 0.50 and a lead of at least 0.09 over other groups. These are empirical settings. The second pass always requires this support, and Conservative also requires a minimum score of 0.51 across examples. It checks current assignments, reliable detections, active embeddings, previous rejection, conflicting candidates in the same photo and other members in that photo.
- Grouped review requires all candidate pairs within a set to score at least 0.56. Duplicate proposals compare normalized group averages, checking up to three nearest neighbors per group at 0.56 or higher. Both are display heuristics. Shared poses, similar relatives or unusual lighting can mislead them.
- The database stores settings, quality and separation decisions alongside sensitive membership records. Comparisons stay local. Clearing the image cache preserves these records. Large catalogues can take longer to analyze. See [evaluation](evaluation.md).
