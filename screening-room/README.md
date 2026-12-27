# Phone screening room (חדר ההקרנה)

A private claude.ai artifact: watch on the phone, leave timecoded notes, approve.
https://claude.ai/artifact/FN1gpk71khfUCU5hwQiBZK (slug `744efbc9-aa93-4f91-a884-f4e0e6d2f052`)

- `index.html`: the page. `mac_room.py`: the bridge to the Mac screening room (needs ffmpeg).
- Database: `catalog/films`, `catalog/items` (one map each, by id), `notes/{id}`, `reviews/{itemId}`.
- Videos are artifact assets: 32 MiB a file, 1 GiB in all, so a long film is cut into parts that play as one.
  1 GiB is roughly 5 to 7 hours of film. Load in batches, delete the assets of approved films.

## Load films from the Mac (run by Claude, on the Mac)
1. `db_get` `catalog/items` to `items.json`; `list_assets` for the space left.
2. `python3 mac_room.py prepare "$HOME/Desktop/Goldratt/Edited Videos" items.json out/ --film mf1 gilwest`
3. `upload_asset` each part in `out/manifest.json`. Then one `db_write` merge on `catalog/items`:
   `{"items": {"<id>": {"parts": [{"id": "<opaque_id>", "dur": <dur>}, ...]}}}`, parts in order.

## Bring notes and approvals back to the Mac
1. `db_get` `catalog/items`; `db_list` `notes` and `reviews` to files.
2. Close the Mac screening room, then
   `python3 mac_room.py merge "$HOME/Desktop/Goldratt/Edited Videos" items.json notes.jsonl reviews.jsonl`
   It backs up the state file first and can be run again safely. Then run goldratt-room-sync as usual.
3. When a note is fixed: `db_write` update `notes/{id}` with `{"done": true}`.
