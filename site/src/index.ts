import { Hono } from "hono";
import { z } from "zod";
import puzzles from "./puzzles.json";

const FOCAL = 0.5 / Math.tan(((106.26 / 2) * Math.PI) / 180);
const Guess = z.object({
  id: z.string().max(64),
  x: z.number().min(0).max(1),
  y: z.number().min(0).max(1),
});

type Point = { x: number; y: number };

const ray = ({ x, y }: Point) => [x - 0.5, ((y - 0.5) * 9) / 16, FOCAL] as const;

function angleBetween({ a, b }: { a: Point; b: Point }) {
  const [p, q] = [ray(a), ray(b)];
  const dot = p[0] * q[0] + p[1] * q[1] + p[2] * q[2];
  return (Math.acos(Math.min(1, dot / (Math.hypot(...p) * Math.hypot(...q)))) * 180) / Math.PI;
}

const app = new Hono();

app.get("/api/rounds", (c) => c.json(puzzles.map(({ id, map, place }) => ({ id, map, place }))));

app.post("/api/guess", async (c) => {
  const guess = Guess.safeParse(await c.req.json().catch(() => null));
  if (!guess.success) return c.json({ error: "Invalid guess" }, 400);
  const puzzle = puzzles.find(({ id }) => id === guess.data.id);
  if (!puzzle) return c.json({ error: "Unknown round" }, 404);
  const degrees = angleBetween({ a: guess.data, b: puzzle });
  const points = Math.round(1000 * Math.exp(-Math.max(0, degrees - 0.5) / 5));
  return c.json({
    degrees,
    points,
    answer: { x: puzzle.x, y: puzzle.y },
    reveal: `/media/${puzzle.reveal}.mp4`,
  });
});

export default app;
