"""Contact sheets for checking a batch by eye: the paused frame with the answer, the moment of the shot, and a close-up."""
import glob, json, os, subprocess, sys
import numpy as np
batch = sys.argv[1]; F = 640 / np.tan(np.radians(53.13)); cells = []; os.makedirs(f"{batch}/review", exist_ok=True)
def run(*a): subprocess.run(list(map(str, a)), check=True)
for i, q in enumerate(json.load(open(f"{batch}/puzzles.json")), 1):
    clip = glob.glob(f"{batch}/render/job{q['job']}/**/sequence-{q['sequence']}-tick-*.avi", recursive=True)[0]
    pi, y = np.radians(q["viewer_angles"]); fw = np.array([np.cos(pi)*np.cos(y), np.cos(pi)*np.sin(y), -np.sin(pi)])
    rt = np.array([np.sin(y), -np.cos(y), 0]); up = np.cross(rt, fw); d = np.array(q["enemy_head"]) - q["viewer_eye"]
    px, py = 640 + F*(d@rt)/(d@fw), 360 - F*(d@up)/(d@fw)
    for k, t in (("a", q["pause_tick"]), ("b", q["answer_tick"])):
        run("ffmpeg", "-v", "error", "-y", "-i", clip, "-vf", f"select=eq(n\\,{t - q['start_tick']})", "-frames:v", 1, "-update", 1, f"{batch}/review/{k}.png")
    a, b, c = (f"{batch}/review/{k}.png" for k in "abc")
    run("magick", b, "-crop", f"426x240+{int(np.clip(px-213, 0, 854))}+{int(np.clip(py-120, 0, 480))}", "+repage", "-resize", "640x360!", c)
    run("magick", a, "-fill", "none", "-stroke", "red", "-strokewidth", 4, "-draw", f"circle {px:.0f},{py:.0f} {px+20:.0f},{py:.0f}", "-resize", "640x", a)
    run("magick", b, "-resize", "640x", b)
    run("magick", a, b, c, "+append", "-resize", "1200x", "-fill", "yellow", "-pointsize", 34, "-gravity", "northwest", "-annotate", "+6+4", f"{i} {q['enemy_place']}", f"{batch}/review/row{i}.png"); cells.append(f"{batch}/review/row{i}.png")
for k in range(0, len(cells), 10): run("magick", "montage", *cells[k:k+10], "-tile", "2x", "-geometry", "+4+4", f"{batch}/review/sheet{k//10+1}.png")
for f in [*cells, a, b, c]: os.remove(f)
