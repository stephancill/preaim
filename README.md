# Preaim

Guess where the enemy peeks, in clips from real Counter-Strike 2 matchmaking.

Play it at https://preaim.stupidtech.net

A clip pauses just before an enemy comes into view. You click where you would shoot, and score by how many degrees you were from their head.

## Run the site

```sh
cd site
bun install
bun run dev
```

`bun run check` type-checks, lints and checks formatting. Pushes to `main` deploy.

## Make new clips

You need CS2 demos in `demos/`, [uv](https://docs.astral.sh/uv/), ffmpeg, and a Windows PC with CS2 and [CS Demo Manager](https://cs-demo-manager.com). See [docs/IMPLEMENTATION_NOTES.md](docs/IMPLEMENTATION_NOTES.md) for the steps.

Never join a VAC-secured server from a game started by the recording tools.

## Credits

Built with [awpy](https://github.com/pnxenopoulos/awpy), [demoparser](https://github.com/LaihoE/demoparser), [CS Demo Manager](https://github.com/akiver/cs-demo-manager) and [HLAE](https://github.com/advancedfx/advancedfx). Some clips come from demos collected by [DKM GAMING](https://huggingface.co/datasets/dkmgaming/cs2-demos).

Counter-Strike 2 and its assets, including the footage and the headshot sound, belong to Valve. This project is not affiliated with Valve.
