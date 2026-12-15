"""Set each clip's answer: where the enemy's head is after a short reaction time, or when the viewer
first fires if that is sooner, and the place name for where they first appear."""
import argparse, glob, json, os
from collections import defaultdict
import numpy as np
from awpy import VisibilityChecker
from demoparser2 import DemoParser

p = argparse.ArgumentParser()
p.add_argument("--reaction", type=float, default=0.15, help="longest time between the enemy appearing and the answer, in seconds")
p.add_argument("--batch", required=True)
a_ = p.parse_args()
delay = round(a_.reaction * 64)
path = f"{a_.batch}/puzzles.json"
puzzles = json.load(open(path)); files = {os.path.basename(f): f for f in glob.glob("demos/**/*.dem", recursive=True)}
rejected = set(json.load(open(f"{a_.batch}/rejected.json")) if os.path.exists(f"{a_.batch}/rejected.json") else [])
groups = defaultdict(list)
for q in puzzles: groups[q["demo"]].append(q)
F = ["X", "Y", "Z", "duck_amount", "is_alive", "last_place_name"]
for demo, qs in groups.items():
    vis = VisibilityChecker(qs[0]["map"])
    ticks = sorted({q["reveal_tick"] + d for q in qs for d in range(delay + 1)})
    parser = DemoParser(files[demo])
    at = {(int(r.tick), str(r.steamid)): r for r in parser.parse_ticks(F, ticks=ticks).itertuples()}
    shots = [(int(r.tick), str(r.user_steamid)) for r in parser.parse_event("weapon_fire").itertuples()]
    eye = lambda r: np.array([r.X, r.Y, r.Z + 64 - 18 * (r.duck_amount or 0)])
    for q in qs:
        end = q["reveal_tick"] + delay
        fired = min((u for u, who in shots if who == q["viewer"] and q["reveal_tick"] <= u <= end), default=None)
        q["answer_is_shot"] = fired is not None
        # If the enemy is killed sooner than that, the shot was possible sooner: use their last moment alive.
        t = max(u for u in range(q["reveal_tick"], (end if fired is None else fired) + 1) if at[(u, q["enemy"])].is_alive)
        e, v = at[(t, q["enemy"])], at[(t, q["viewer"])]
        first = eye(at[(q["reveal_tick"], q["enemy"])]); head = eye(e); pe = np.array(q["viewer_eye"])
        a, b = first - pe, head - pe
        q["shift_deg"] = round(float(np.degrees(np.arccos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1)))), 2)
        pi, y = np.radians(q["viewer_angles"]); d = b / np.linalg.norm(b)
        q["centre_error_deg"] = round(float(np.degrees(np.arccos(np.clip(d @ [np.cos(pi)*np.cos(y), np.cos(pi)*np.sin(y), -np.sin(pi)], -1, 1)))), 2)
        q["enemy_alive"], q["viewer_alive"] = bool(e.is_alive), bool(v.is_alive)
        q["visible_paused"] = vis.is_visible(tuple(pe), tuple(head)); q["visible_live"] = vis.is_visible(tuple(eye(v)), tuple(head))
        q["answer_tick"], q["enemy_head"], q["enemy_place"] = t, [round(float(x), 1) for x in head], at[(q["reveal_tick"], q["enemy"])].last_place_name
json.dump(puzzles, open(path, "w"), indent=1)
n = 0
for i, q in enumerate(puzzles, 1):
    if i in rejected: continue
    n += 1
    print(n, f"({i})", q["map"], q["enemy_place"], "delay ms", round((q["answer_tick"] - q["reveal_tick"]) / 64 * 1000), "(first shot)" if q["answer_is_shot"] else "", "moved", q["shift_deg"], "from centre", q["centre_error_deg"], *[k for k in ("enemy_alive", "viewer_alive", "visible_paused", "visible_live") if not q[k]] and ["FAILS:"], *[k for k in ("enemy_alive", "viewer_alive", "visible_paused", "visible_live") if not q[k]])
