# Anima Studio

**Animate your 3D character by talking to the AI you already use. Watch it move in your browser, click on what you do not like, and say what you want.**

![The studio: the dummy running, with the list of movements and the box for requests](docs/images/studio.jpg)

This is a skill: instructions and small tools that you add to the AI you already use, such as Claude Code, Codex or Gemini CLI. It opens a studio on your own computer, puts movements on your characters, and gives you a file for your game.

**New here? Start with the [five-step guide](docs/getting-started.md).** No animation knowledge needed.

## How it works

1. **The studio opens in your browser** with a dummy that is already running.
2. **You bring your character**, if you have one: a GLB with bones. Your file is never changed; a copy receives the run.
3. **You ask for a movement in your own words.** The AI tells you what it understood, shows you the main poses, and only then makes the whole movement.
4. **You correct it.** Pause, click on the arm, write "higher". Every correction is a new version, beside the old one.
5. **You get one GLB file** with your character and its movements, ready for a game or a website.

![The run that comes with it, seen from the front and from the side](docs/images/run.jpg)

**Need a character first?** [MeshCrafter3D](https://github.com/tonymich19/meshcrafter3d) builds 3D models from your images.

## What comes with it

- The studio: play, slow down, go frame by frame, look from any side, compare two versions, click and ask.
- A dummy, with every bone down to the fingers.
- One movement, a run.
- The tools that put a movement on another character, make new ones, and write the final file.

Other movements are made with you, one at a time.

## What you need

- **An AI that can work on your computer:** run commands, write files and look at images.
- **[Python](https://www.python.org/downloads/) 3.10 or newer**, with `numpy`.
- A browser.

The page opens only on your computer, and the studio itself sends nothing anywhere. What your AI reads goes to the company of that AI, as always.

## Install

Download this repository (green **Code** button, **Download ZIP**, then unzip). Then copy the folder `skills/anima-studio` to where your AI looks for skills:

| AI | Folder | Tested by us |
|---|---|---|
| Claude Code | `~/.claude/skills/` | instructions and tools yes, on Windows; automatic installation not yet |
| Codex | `~/.agents/skills/` | not yet |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/` | not yet |
| Any other AI agent | keep the folder anywhere and tell the AI to read the `SKILL.md` in it | not yet |

`~` is your user folder. Or let the AI do it: open it in the unzipped folder and send

```text
Install the skill in the folder skills/anima-studio for yourself, then check that my computer has everything it needs.
```

Then:

```text
Use the anima-studio skill. Open the studio and show me around.
```

## Honest limits

- Characters on two legs, with bones. It does not add bones to a model that has none.
- Hair, clothes and tails do not swing by themselves.
- A new movement takes some conversation. The first version is rarely the last.
- Wide clothes can swallow a hand. The AI looks for it and opens the arms.
- Tested on Windows. It is written for Mac and Linux too, not tested there yet.
- You need the right to use the models you bring, above all if you sell or publish the result.

## Tell us what to improve

Made something? Did something go wrong? **[Send feedback](https://github.com/tonymich19/anima-studio/issues/new/choose).** At the end of each movement the AI writes the text for you. You read it, and you send it if you want: nothing is ever sent by itself. The page is public, so leave out private pictures and data.

**Like it? [Leave a star](https://github.com/tonymich19/anima-studio)** at the top right of this page. It helps other people find the project. Your AI can do it for you too, if you ask:

```text
Star the anima-studio project on GitHub for me.
```

## For developers

The skill is in [skills/anima-studio](skills/anima-studio/SKILL.md). To test it, in the main folder:

```
python -m unittest discover -s tests
node --import ./tests/loader.mjs --test tests/app.test.mjs tests/game.test.mjs
```

## License

[GPL-3.0-or-later](LICENSE). You may use, change, share and sell this skill. If you distribute it, changed or not, keep it under the same license and include the source.

**The movements and files you make are not covered by it.** They are yours, for any game, even when they contain the run or the dummy that come with the studio. The exact words are in the [notice](skills/anima-studio/NOTICE.md).

The studio draws with [three.js](https://threejs.org), which is included under its [MIT license](skills/anima-studio/app/vendor/LICENSE).

Copyright (C) 2026 the Anima Studio authors.
