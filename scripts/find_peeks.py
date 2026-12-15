"""Find moments where an enemy comes into a player's view from behind cover.

For every living (viewer, enemy) pair, line of sight is raycast from the viewer's eyes to the
enemy's head against the map's collision mesh. A peek is the first visible tick after the enemy
has been hidden for a while. The clip would pause just before that tick, and the answer is the
enemy's head position after a short reaction time, or when the viewer first fires if that is sooner.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import polars as pl
from awpy import VisibilityChecker
from demoparser2 import DemoParser

TICKRATE = 64
STEP = 4  # ticks between visibility samples; the reveal is then refined to a single tick
EYE_STAND, EYE_DUCK = 64.0, 46.0
SMOKE_RADIUS, SMOKE_TICKS = 220.0, 22 * TICKRATE  # generous, since smoke spreads to fill the space
FIELDS = ["X", "Y", "Z", "pitch", "yaw", "duck_amount", "is_alive", "team_num",
          "flash_duration", "is_scoped", "is_airborne", "active_weapon_name", "total_rounds_played"]


def view_dirs(pitch, yaw):
    p, y = np.radians(pitch), np.radians(yaw)
    return np.stack([np.cos(p) * np.cos(y), np.cos(p) * np.sin(y), -np.sin(p)], axis=-1)


def angle_deg(a, b):
    a = a / np.linalg.norm(a, axis=-1, keepdims=True)
    b = b / np.linalg.norm(b, axis=-1, keepdims=True)
    return np.degrees(np.arccos(np.clip((a * b).sum(-1), -1, 1)))


def frame_offset(pitch, yaw, target):
    """Horizontal and vertical offset of a direction from the view centre, in degrees."""
    d = target / np.linalg.norm(target)
    t_yaw = np.degrees(np.arctan2(d[1], d[0]))
    t_pitch = -np.degrees(np.arcsin(d[2]))
    return (t_yaw - yaw + 180) % 360 - 180, t_pitch - pitch


def segment_hits_sphere(a, b, centre, radius):
    ab = b - a
    t = np.clip(np.dot(centre - a, ab) / max(np.dot(ab, ab), 1e-6), 0, 1)
    return np.linalg.norm(a + t * ab - centre) < radius


def event(parser, name, **kw):
    try:
        df = parser.parse_event(name, **kw)
        return df if hasattr(df, "columns") else None
    except Exception as e:
        if "not found" in str(e).lower():
            return None
        raise


def load(parser, lo, hi):
    df = pl.from_pandas(parser.parse_ticks(FIELDS, ticks=list(range(lo, hi + 1))))
    df = df.filter(pl.col("team_num").cast(pl.Int64).is_in([2, 3])).with_columns(pl.col("steamid").cast(pl.Utf8))
    ids = sorted(df["steamid"].unique().to_list())
    n = hi - lo + 1
    ti = df["tick"].to_numpy() - lo
    pi = df["steamid"].replace_strict({s: i for i, s in enumerate(ids)}, return_dtype=pl.Int64).to_numpy()
    out = {}
    for f in FIELDS:
        if f == "active_weapon_name":
            a = np.full((n, len(ids)), "", dtype=object)
            a[ti, pi] = df[f].fill_null("").to_numpy()
        else:
            a = np.full((n, len(ids)), np.nan)
            a[ti, pi] = df[f].cast(pl.Float64).to_numpy()
        out[f] = a
    pos = np.stack([out["X"], out["Y"], out["Z"]], axis=-1)
    out["eye"] = pos.copy()
    out["eye"][..., 2] += EYE_STAND - (EYE_STAND - EYE_DUCK) * np.nan_to_num(out["duck_amount"])
    out["pos"] = pos
    out["alive"] = np.nan_to_num(out["is_alive"]) > 0
    return ids, out


def find(path, a):
    parser = DemoParser(str(path))
    map_name = parser.parse_header()["map_name"]
    vis = VisibilityChecker(map_name)
    deaths = event(parser, "player_death", other=["is_warmup_period"])
    deaths = deaths[~deaths["is_warmup_period"].astype(bool)]
    freeze = sorted(event(parser, "round_freeze_end")["tick"].astype(int))
    ends = sorted(event(parser, "round_officially_ended")["tick"].astype(int)) + [int(deaths["tick"].max()) + 64]
    smokes = event(parser, "smokegrenade_detonate")
    smokes = [] if smokes is None else [(int(r.tick), np.array([r.x, r.y, r.z + 60.0])) for r in smokes.itertuples()]

    fired = {}
    for r in event(parser, "weapon_fire").itertuples():
        fired.setdefault(str(r.user_steamid), []).append(int(r.tick))
    reasons, peeks = Counter(), []
    hidden_n = int(a.hidden * TICKRATE / STEP)
    for start in freeze:
        end = next((e for e in ends if e > start), None)
        if end is None or end - start < TICKRATE * 5:
            continue
        ids, s = load(parser, start, end)
        idx = np.arange(0, end - start + 1, STEP)
        for v in range(len(ids)):
            for e in range(len(ids)):
                tv, te = s["team_num"][idx, v], s["team_num"][idx, e]
                ok = s["alive"][idx, v] & s["alive"][idx, e] & (tv != te) & ~np.isnan(tv) & ~np.isnan(te)
                if ok.sum() <= hidden_n:
                    continue
                seen = np.zeros(len(idx), bool)
                w = np.where(ok)[0]
                seen[w] = vis.is_visible_many(s["eye"][idx[w], v], s["eye"][idx[w], e]).to_numpy()
                for k in np.where(seen[1:] & ~seen[:-1])[0] + 1:
                    if k < hidden_n or seen[k - hidden_n:k].any() or not ok[k - hidden_n:k].all():
                        continue
                    t = next(u for u in range(idx[k - 1] + 1, idx[k] + 1)
                             if u == idx[k] or vis.is_visible(tuple(s["eye"][u, v]), tuple(s["eye"][u, e])))
                    reasons["reveals"] += 1
                    f = max(t - a.pause_ticks, 0)
                    aim = min([t + round(a.reaction * TICKRATE), end - start] + [u - start for u in fired.get(ids[v], []) if u >= start + t])
                    eye, head = s["eye"][t, v], s["eye"][aim, e]
                    # Measured from the paused frame, because that is what the player aims on.
                    to_head = head - s["eye"][f, v]
                    centre = float(angle_deg(view_dirs(s["pitch"][f, v], s["yaw"][f, v]), to_head))
                    dx, dy = frame_offset(s["pitch"][f, v], s["yaw"][f, v], to_head)
                    dist = float(np.linalg.norm(head - eye))
                    later = min(t + int(a.stay * TICKRATE), end - start)
                    span = slice(max(t - int(0.5 * TICKRATE), 0), t + 1)
                    turn = float(angle_deg(view_dirs(s["pitch"][span.start, v], s["yaw"][span.start, v]),
                                           view_dirs(s["pitch"][t, v], s["yaw"][t, v])))
                    move = lambda p: float(np.linalg.norm(s["pos"][t, p, :2] - s["pos"][span.start, p, :2]) * TICKRATE / (t - span.start))
                    stays = s["alive"][later, e] and s["alive"][later, v] or any(
                        start + t <= d <= start + later for d in deaths["tick"])
                    still = vis.is_visible_many(s["eye"][t:later + 1, v], s["eye"][t:later + 1, e]).to_numpy().mean()
                    others = [o for o in range(len(ids)) if o != e and s["alive"][f, o]
                              and s["team_num"][f, o] == s["team_num"][f, e]
                              and abs(frame_offset(s["pitch"][f, v], s["yaw"][f, v], s["eye"][f, o] - s["eye"][f, v])[0]) < 53
                              and vis.is_visible(tuple(s["eye"][f, v]), tuple(s["eye"][f, o]))]
                    smoked = any(st <= start + t <= st + SMOKE_TICKS and (segment_hits_sphere(eye, head, c, SMOKE_RADIUS) or segment_hits_sphere(s["eye"][aim, v], head, c, SMOKE_RADIUS))
                                 for st, c in smokes)
                    # If the viewer is the one moving round the corner, the answer is inside a wall on the paused frame.
                    from_pause = vis.is_visible(tuple(s["eye"][f, v]), tuple(head))
                    soon = min(t + a.second_enemy_ticks, end - start)
                    second = any(o not in (e, v) and s["alive"][soon, o] and s["team_num"][soon, o] == s["team_num"][f, e]
                                 and abs(frame_offset(s["pitch"][soon, v], s["yaw"][soon, v], s["eye"][soon, o] - s["eye"][soon, v])[0]) < a.max_x
                                 and vis.is_visible(tuple(s["eye"][soon, v]), tuple(s["eye"][soon, o])) for o in range(len(ids)))
                    weapon = str(s["active_weapon_name"][f, v])
                    # Jumps, drops and falls make the head height a guess, for either player.
                    around = slice(max(f - int(0.5 * TICKRATE), 0), aim + 1)
                    airborne = np.nan_to_num(s["is_airborne"][around][:, [v, e]]).max() > 0
                    chest = s["pos"][aim, e] + [0, 0, 40 - 12 * np.nan_to_num(s["duck_amount"][aim, e])]
                    body = vis.is_visible(tuple(s["eye"][aim, v]), tuple(chest))
                    swing = float(angle_deg(view_dirs(s["pitch"][f, v], s["yaw"][f, v]), view_dirs(s["pitch"][aim, v], s["yaw"][aim, v])))
                    checks = [
                        ("outside the picture", abs(dx) > a.max_x or abs(dy) > a.max_y),
                        ("already at the crosshair", centre < a.min_centre),
                        ("too close or far", not a.min_dist <= dist <= a.max_dist),
                        ("enemy barely moving", move(e) < a.min_speed),
                        ("viewer turning", turn > a.max_turn),
                        ("smoke in the way", smoked),
                        ("flashed or scoped", s["flash_duration"][t, v] > 0 or s["is_scoped"][f, v] > 0),
                        ("another enemy already visible", bool(others)),
                        ("someone jumping or falling", airborne),
                        ("body still hidden", not body),
                        ("camera swings", swing > a.max_swing),
                        ("dead before a realistic shot", not s["alive"][aim, e] or not s["alive"][aim, v]),
                        ("answer hidden from the paused view", not from_pause),
                        ("second enemy appears too", second),
                        ("only a glimpse", not stays or still < a.min_still),
                        ("no gun out", any(x in weapon.lower() for x in ("knife", "bayonet", "dagger", "karambit", "grenade", "flash", "molotov", "c4", "smoke", "decoy")) or not weapon),
                    ]
                    failed = next((name for name, bad in checks if bad), None)
                    if failed:
                        reasons[failed] += 1
                        continue
                    nxt = deaths[(deaths["tick"] >= start + t) & (deaths["tick"] <= start + t + 3 * TICKRATE)]
                    fought = {(str(r.attacker_steamid), str(r.user_steamid)) for r in nxt.itertuples()}
                    peeks.append({
                        "demo": path.name, "map": map_name, "round": int(np.nanmax(s["total_rounds_played"][t])) + 1,
                        "pause_tick": start + f, "reveal_tick": start + t, "answer_tick": start + aim,
                        "viewer": ids[v], "enemy": ids[e], "weapon": weapon,
                        "centre_error_deg": round(centre, 2), "offset_x_deg": round(float(dx), 2), "offset_y_deg": round(float(dy), 2),
                        "distance": round(dist), "enemy_speed": round(move(e)), "viewer_speed": round(move(v)),
                        "viewer_kills_enemy": (ids[v], ids[e]) in fought, "enemy_kills_viewer": (ids[e], ids[v]) in fought,
                        "viewer_eye": [round(float(x), 1) for x in s["eye"][f, v]],
                        "viewer_angles": [round(float(s["pitch"][f, v]), 2), round(float(s["yaw"][f, v]), 2)],
                        "enemy_head": [round(float(x), 1) for x in head],
                    })
    return peeks, reasons, len(freeze)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("demos", nargs="+", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--hidden", type=float, default=2.0, help="seconds out of sight before the peek")
    p.add_argument("--stay", type=float, default=0.35, help="seconds to check after the reveal")
    p.add_argument("--min-still", type=float, default=0.7, help="share of that time the head must stay visible")
    p.add_argument("--pause-ticks", type=int, default=8, help="ticks between the pause and the reveal")
    p.add_argument("--second-enemy-ticks", type=int, default=16, help="reject if another enemy shows up this soon after")
    p.add_argument("--reaction", type=float, default=0.15, help="longest time between the reveal and the answer, in seconds")
    p.add_argument("--max-x", type=float, default=40)
    p.add_argument("--max-y", type=float, default=22)
    p.add_argument("--min-centre", type=float, default=2.5)
    p.add_argument("--min-dist", type=float, default=250)
    p.add_argument("--max-dist", type=float, default=1100)
    p.add_argument("--max-swing", type=float, default=15)
    p.add_argument("--min-speed", type=float, default=80)
    p.add_argument("--max-turn", type=float, default=15)
    a = p.parse_args()
    everything = []
    for demo in a.demos:
        peeks, reasons, rounds = find(demo, a)
        fights = sum(q["viewer_kills_enemy"] or q["enemy_kills_viewer"] for q in peeks)
        print(f"{demo.name}: {rounds} rounds, {reasons.pop('reveals')} reveals, {len(peeks)} candidates, {fights} ending in a kill between the two")
        print("   rejected:", dict(reasons.most_common()))
        everything += peeks
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(everything, indent=1))
    print("wrote", len(everything), "to", a.out)


if __name__ == "__main__":
    main()
