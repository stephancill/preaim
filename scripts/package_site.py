"""Build the public game's clips and answers from every reviewed batch. Answers go to the worker, never to public/."""
import glob, json, os, re, secrets, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from demoparser2 import DemoParser
W, H = 1280, 720
F = (W / 2) / np.tan(np.radians(106.26 / 2))
MAPS = {"de_cache": "Cache", "de_nuke": "Nuke", "de_dust2": "Dust II", "de_anubis": "Anubis", "de_inferno": "Inferno"}
SPECIAL = {"ForkLift": "Forklift", "TopofMid": "Top of Mid", "BackofB": "Back of B"}
SKIP = {("out/batch1", 11)}  # another player stands next to the answer
files = {os.path.basename(f): f for f in glob.glob("demos/**/*.dem", recursive=True)}
place = lambda raw: SPECIAL.get(raw) or re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", raw)
def project(eye, ang, p):
    pi, y = np.radians(ang); fw = np.array([np.cos(pi)*np.cos(y), np.cos(pi)*np.sin(y), -np.sin(pi)])
    rt = np.array([np.sin(y), -np.cos(y), 0.0]); up = np.cross(rt, fw); d = np.array(p) - np.array(eye)
    return W/2 + F*(d@rt)/(d@fw), H/2 - F*(d@up)/(d@fw)
picked = []
for batch in sorted(glob.glob("out/batch*")):
    rejected = set(json.load(open(f"{batch}/rejected.json")))
    for i, q in enumerate(json.load(open(f"{batch}/puzzles.json")), 1):
        if i not in rejected and (batch, i) not in SKIP: picked.append((batch, i, q))
jumping = set()
for demo in {q["demo"] for _, _, q in picked}:
    qs = [(b, i, q) for b, i, q in picked if q["demo"] == demo]
    df = DemoParser(files[demo]).parse_ticks(["is_airborne"], ticks=sorted({t for *_, q in qs for t in range(q["pause_tick"] - 32, q["answer_tick"] + 1)}))
    for b, i, q in qs:
        near = df[(df.tick >= q["pause_tick"] - 32) & (df.tick <= q["answer_tick"]) & df.steamid.astype(str).isin([q["viewer"], q["enemy"]])]
        if near.is_airborne.any(): jumping.add((b, i))
print("left out for jumping:", sorted(jumping))
shutil.rmtree("site/public/media", ignore_errors=True); os.makedirs("site/public/media")
def build(item):
    batch, i, q = item
    [src] = glob.glob(f"{batch}/render/job{q['job']}/**/sequence-{q['sequence']}-tick-*.avi", recursive=True)
    cut = (q["pause_tick"] - q["start_tick"]) / 64; lead, reveal = secrets.token_hex(8), secrets.token_hex(16)
    enc = ["-map_metadata", "-1", "-c:v", "libx264", "-crf", "23", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-t", f"{cut + 1/64:.4f}", *enc, f"site/public/media/{lead}.mp4"], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{cut:.4f}", "-i", src, *enc, f"site/public/media/{reveal}.mp4"], check=True)
    x, y = project(q["viewer_eye"], q["viewer_angles"], q["enemy_head"])
    return {"id": lead, "map": MAPS[q["map"]], "place": place(q["enemy_place"]), "x": round(x / W, 5), "y": round(y / H, 5), "reveal": reveal}
with ThreadPoolExecutor(4) as pool: out = list(pool.map(build, [p for p in picked if p[:2] not in jumping]))
assert all(0 < p["x"] < 1 and 0 < p["y"] < 1 for p in out)
json.dump(out, open("site/src/puzzles.json", "w"), indent=1); print(len(out), "clips")
