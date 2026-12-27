#!/usr/bin/env python3
"""Bridge between the Mac screening room and the phone screening room. Runs on the Mac.

prepare  Compress films for the phone and cut them into parts small enough to upload.
           python3 mac_room.py prepare "<Edited Videos dir>" items.json out/ [--film ID ...] [--limit N]
merge    Bring notes and approvals made on the phone into the Mac room's state file.
           python3 mac_room.py merge "<Edited Videos dir>" items.json notes.jsonl reviews.jsonl

items.json is the phone room's catalog/items document. notes.jsonl and reviews.jsonl are
listings of those collections: one {"id":..., "data":{...}} per line.
"""
import argparse, json, math, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

MAX_PART = 29 * 1024 * 1024  # the upload limit is 32 MiB a file

def rows(path):
    with open(path, encoding="utf-8") as f:
        return {r["id"]: r["data"] for r in map(json.loads, filter(str.strip, f))}

def catalog(path):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    doc = doc.get("data", doc)
    return doc["items"]

def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]))

def encode(src, dst):
    scale = "scale='if(gt(iw,ih),-2,min(540,trunc(iw/2)*2))':'if(gt(iw,ih),min(540,trunc(ih/2)*2),-2)'"
    subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?", "-vf", scale,
        "-c:v", "libx264", "-preset", "medium", "-crf", "27", "-maxrate", "900k", "-bufsize", "1800k", "-pix_fmt", "yuv420p",
        "-force_key_frames", "expr:gte(t,n_forced*2)", "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-movflags", "+faststart", str(dst)])

def split(src, outdir, key):
    """Cut without re-encoding; shorten the parts until each one fits."""
    size, dur = src.stat().st_size, duration(src)
    n = max(1, math.ceil(size / MAX_PART))
    while True:
        for old in outdir.glob(key + "-*.mp4"):
            old.unlink()
        if n == 1:
            shutil.copy(src, outdir / f"{key}-00.mp4")
        else:
            subprocess.check_call(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-map", "0", "-c", "copy", "-f", "segment",
                "-segment_time", str(math.ceil(dur / n)), "-reset_timestamps", "1", "-segment_format_options", "movflags=+faststart",
                str(outdir / f"{key}-%02d.mp4")])
        parts = sorted(outdir.glob(key + "-*.mp4"))
        if all(p.stat().st_size <= MAX_PART for p in parts):
            return [{"file": str(p.resolve()), "dur": round(duration(p), 3)} for p in parts]
        n += 1

def prepare(a):
    root, out = Path(a.dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    mpath = out / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {}
    todo = [(k, v) for k, v in catalog(a.items).items() if v.get("src") and not v.get("parts") and k not in manifest and (not a.film or v["film"] in a.film)]
    # what is still waiting for approval goes first, then by the film's place in the list
    todo.sort(key=lambda kv: (bool(kv[1].get("okMac")), kv[1].get("rank", 999), kv[1].get("order", 0)))
    missing = []
    for k, v in todo[:a.limit]:
        src = root / v["src"]
        if not src.exists():
            missing.append(v["src"]); continue
        print("·", v["src"], flush=True)
        with tempfile.TemporaryDirectory() as t:
            small = Path(t) / "small.mp4"
            encode(src, small)
            manifest[k] = {"film": v["film"], "src": v["src"], "parts": split(small, out, k)}
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(json.dumps({"ready": len(manifest), "missing": missing}, ensure_ascii=False))

def merge(a):
    path = Path(a.dir) / ".screening_room_state.json"
    st = json.loads(path.read_text(encoding="utf-8"))
    items = catalog(a.items)
    notes, approved = st.setdefault("notes", []), st.setdefault("approved", {})
    seen = {n.get("phoneId") for n in notes}
    added = changed = 0
    for i, n in rows(a.notes).items():
        src = items.get(n.get("item"), {}).get("src")
        if src and i not in seen:
            notes.append({"src": src, "file": os.path.basename(src), "t": n["t"], "text": n["text"], "at": n["at"], "phoneId": i}); added += 1
    for k, r in rows(a.reviews).items():
        src = items.get(k, {}).get("src")
        if src and bool(approved.get(src)) != bool(r["ok"]):
            if r["ok"]: approved[src] = True
            else: approved.pop(src, None)
            changed += 1
    if added or changed:
        shutil.copy(path, path.with_name(f"{path.name}.bak-{int(time.time())}"))
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, path)
    print(json.dumps({"notes_added": added, "approvals_changed": changed}))

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
s = p.add_subparsers(required=True)
q = s.add_parser("prepare"); q.add_argument("dir"); q.add_argument("items"); q.add_argument("out"); q.add_argument("--film", nargs="*"); q.add_argument("--limit", type=int); q.set_defaults(fn=prepare)
q = s.add_parser("merge"); q.add_argument("dir"); q.add_argument("items"); q.add_argument("notes"); q.add_argument("reviews"); q.set_defaults(fn=merge)
if __name__ == "__main__":
    a = p.parse_args(); a.fn(a)
