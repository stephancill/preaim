import sys
from demoparser2 import DemoParser
for path in sys.argv[1:]:
    print("=====", path.split("/")[-1])
    try:
        p = DemoParser(path)
        h = p.parse_header()
        print({k: h.get(k) for k in ("map_name", "server_name", "patch_version", "demo_version_name")})
        d = p.parse_event("player_death", player=["X", "Y", "Z", "pitch", "yaw"], other=["total_rounds_played", "is_warmup_period"])
        d = d[d["is_warmup_period"] == False]
        guns = d[d["attacker_steamid"].notna() & (d["attacker_steamid"] != d["user_steamid"])]
        print("deaths", len(d), "player kills", len(guns), "headshots", int(guns["headshot"].sum()), "through smoke", int(guns["thrusmoke"].sum()), "wallbang", int((guns["penetrated"] > 0).sum()))
        print("rounds", int(d["total_rounds_played"].max()) + 1, "players", d["user_steamid"].nunique())
        print("ticks", int(d["tick"].min()), int(d["tick"].max()))
        try:
            r = p.parse_event("rank_update")
            print("rank types", r["rank_type_id"].unique().tolist(), "ranks", sorted(r["rank_old"].tolist()))
        except Exception as e:
            print("no rank data:", e)
    except Exception as e:
        print("FAILED", type(e).__name__, e)
