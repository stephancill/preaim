"""Choose a varied set of peeks and write one CS Demo Manager video job per demo."""
import argparse, glob, json, os
from collections import defaultdict
from demoparser2 import DemoParser

p = argparse.ArgumentParser()
p.add_argument("--peeks", default="out/peeks.json")
p.add_argument("--count", type=int, default=30)
p.add_argument("--skip", default="", help="comma separated parts of demo names to leave out")
p.add_argument("--min-centre", type=float, default=5)
p.add_argument("--remote", required=True, help="working folder on the Windows PC that records the clips")
p.add_argument("--out", required=True)
p.add_argument("--used", default="", help="comma separated puzzles.json files whose fights should not come up again")
p.add_argument("--before", type=float, default=3.0)
p.add_argument("--after", type=float, default=1.5)
a = p.parse_args()
skip = [s for s in a.skip.split(",") if s]
files = {os.path.basename(f): f for f in glob.glob("demos/**/*.dem", recursive=True)}
by_demo = defaultdict(list)
used_before = [q for f in a.used.split(",") if f for q in json.load(open(f))]
for q in json.load(open(a.peeks)):
    if q["centre_error_deg"] < a.min_centre or not (q["viewer_kills_enemy"] or q["enemy_kills_viewer"]) or any(s in q["demo"] for s in skip):
        continue
    # One fight seen from both sides, or the same players again moments later, counts once.
    if any(abs(o["reveal_tick"] - q["reveal_tick"]) < 320 and {o["viewer"], o["enemy"]} & {q["viewer"], q["enemy"]} for o in by_demo[q["demo"]]):
        continue
    if any(o["demo"] == q["demo"] and abs(o["reveal_tick"] - q["reveal_tick"]) < 320 for o in used_before):
        continue
    by_demo[q["demo"]].append(q)
chosen, used = [], defaultdict(int)
while len(chosen) < a.count and any(by_demo.values()):
    for d in list(by_demo):
        if by_demo[d] and len(chosen) < a.count:
            # Prefer viewers not used yet, then spread across the match.
            by_demo[d].sort(key=lambda q: (used[q["viewer"]], (q["reveal_tick"] * 2654435761) % 1000))
            q = by_demo[d].pop(0); used[q["viewer"]] += 1; chosen.append(q)
os.makedirs(a.out, exist_ok=True)
groups = defaultdict(list)
for q in chosen: groups[q["demo"]].append(q)
puzzles = []
for j, (demo, qs) in enumerate(groups.items(), 1):
    names = {str(r.steamid): r.name for r in DemoParser(files[demo]).parse_player_info().itertuples()}
    seqs = []
    for i, q in enumerate(sorted(qs, key=lambda q: q["pause_tick"]), 1):
        start = q["pause_tick"] - int(a.before * 64)
        q["start_tick"], q["job"], q["sequence"] = start, j, i
        puzzles.append(q)
        seqs.append({"number": i, "startTick": start, "endTick": q["reveal_tick"] + int(a.after * 64),
            "showXRay": False, "showAssists": False, "showOnlyDeathNotices": False, "playersOptions": [], "cameras": [],
            "recordAudio": True, "playerVoicesEnabled": False, "deathNoticesDuration": 0,
            "playerCameras": [{"tick": start, "playerSteamId": q["viewer"], "playerName": names[q["viewer"]]}],
            "cfg": "cl_drawhud 0\ncl_draw_only_deathnotices 0"})
    json.dump({"demoPath": rf"{a.remote}\demos\{demo}", "outputFolderPath": rf"{a.remote}\clips\{os.path.basename(a.out)}\job{j}", "recordingSystem": "HLAE",
        "recordingOutput": "video", "encoderSoftware": "FFmpeg", "framerate": 64, "width": 1280, "height": 720,
        "closeGameAfterRecording": True, "concatenateSequences": False, "trueView": True, "sequences": seqs},
        open(f"{a.out}/job{j}.json", "w"), indent=1, ensure_ascii=False)
    print(j, demo, qs[0]["map"], len(qs))
json.dump(puzzles, open(f"{a.out}/puzzles.json", "w"), indent=1)
open(f"{a.out}/demos.txt", "w").write("\n".join(files[d] for d in groups) + "\n")
print("total", len(puzzles), "viewers", len(used))
