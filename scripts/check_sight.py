"""Sanity check for line of sight: on ordinary kills the killer should usually see the victim's
head, and at random moments most enemy pairs should not see each other."""
import sys
import numpy as np
from awpy import VisibilityChecker
from demoparser2 import DemoParser

F = ["X", "Y", "Z", "duck_amount", "pitch", "yaw"]
for path in sys.argv[1:]:
    p = DemoParser(path)
    vis = VisibilityChecker(p.parse_header()["map_name"])
    d = p.parse_event("player_death", other=["is_warmup_period"])
    d = d[(~d["is_warmup_period"].astype(bool)) & d["attacker_steamid"].notna() & (d["attacker_steamid"] != d["user_steamid"])]
    d = d[(d["penetrated"] == 0) & ~d["thrusmoke"].astype(bool) & ~d["weapon"].isin(["hegrenade", "inferno", "molotov", "knife", "planted_c4", "world"])]
    ticks = sorted(set(int(t) - 2 for t in d["tick"]))
    s = p.parse_ticks(F + ["is_alive", "team_num"], ticks=ticks)
    s["steamid"] = s["steamid"].astype(str)
    k = {(int(r.tick), r.steamid): r for r in s.itertuples()}
    eye = lambda r: np.array([r.X, r.Y, r.Z + 64 - 18 * (r.duck_amount or 0)])
    hit = aim = n = 0
    for r in d.itertuples():
        a, v = k.get((int(r.tick) - 2, str(r.attacker_steamid))), k.get((int(r.tick) - 2, str(r.user_steamid)))
        if a is None or v is None:
            continue
        n += 1
        hit += vis.is_visible(tuple(eye(a)), tuple(eye(v)))
        to = eye(v) - eye(a); to /= np.linalg.norm(to)
        pi, y = np.radians(a.pitch), np.radians(a.yaw)
        aim += np.degrees(np.arccos(np.clip(np.dot(to, [np.cos(pi) * np.cos(y), np.cos(pi) * np.sin(y), -np.sin(pi)]), -1, 1))) < 6
    rs = ro = 0
    for t in ticks[::3]:
        g = s[(s["tick"] == t) & s["is_alive"].astype(bool)]
        for a in g[g["team_num"] == 2].itertuples():
            for b in g[g["team_num"] == 3].itertuples():
                ro += 1; rs += vis.is_visible(tuple(eye(a)), tuple(eye(b)))
    print(f"{path.split('/')[-1][:30]}: clean kills {n}, head visible {hit/n:.0%}, aim within 6 deg {aim/n:.0%}; random enemy pairs visible {rs/ro:.0%}")
