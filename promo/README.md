# Promo assets

Everything that builds the launch video, the README GIF and the hero image.

- `video.html`: the launch video as one deterministic page (1920x1080, 33 s). `window.render(t)` draws second `t`, `window.DURATION` is the length and `window.SFX` is the sound cue list.
- `bounces.json`: what the hook says about each agent reply in the video, as `{reply, rule, quote, advice, message}`. `message` is the first line of the text the hook sends back to the agent. `video.html` and `hero.html` take the replies, the rule name, that first line and the advice line from this file and from nowhere else. The two confirmation lines in the install scene are the wording `claude plugin marketplace add` and `claude plugin install` print.
- `bounces.py`: regenerates `bounces.json` by running each reply through `plugins/self-serve/hooks/self_serve.py check --json`. It stops with an error if the hook lets one of the replies pass.
- `render.mjs`: renders `video.html` frame by frame to a silent mp4 and writes `sfx.json`. Needs Node, playwright-core, Chrome and ffmpeg.
- `still.mjs`: screenshots single frames of the video, or `hero.html`.
- `mix.py`: lays the cues in `sfx.json` over the silent render at one measured gain. The music carries the mix, with softened effects underneath.
- `hero.html`: the README hero and social preview, 1280x640.

Icons are from Phosphor (MIT). The sound effects are library files and are not in this repo. `mix.py` looks for `<name>.wav` in the folder `SFX_DIR` points at.

## Rebuild

Run from this folder. `npm install playwright-core` once, and set `CHROME` if Chrome is not at `/usr/bin/google-chrome`.

```sh
# 1. Take the bounce text from the real hook.
python3 bounces.py

# 2. Check a few frames before the full render.
node still.mjs video.html frames 2.3 9.9 11.6 15.9 20.6 26.3 30.5

# 3. Render at 120 fps and blend pairs: 60 fps with motion blur.
BLEND=2 node render.mjs 120 0 33 silent.mp4

# 4. Download the track and mix the audio.
curl -fL "https://files.breakingcopyright.com/song/sappheiros-dawn.mp3" -o dawn.mp3
SFX_DIR=/path/to/sounds python3 mix.py silent.mp4 sfx.json dawn.mp3 ../docs/launch.mp4

# 5. The README GIF: before, sent back, finished.
ffmpeg -y -i silent.mp4 -filter_complex "[0:v]trim=8.4:11.2,setpts=PTS-STARTPTS[a];[0:v]trim=18.0:22.0,setpts=PTS-STARTPTS[b];[0:v]trim=22.0:27.0,setpts=PTS-STARTPTS[c];[a][b][c]concat=n=3:v=1,fps=12,scale=900:-2:flags=lanczos,split[x][y];[x]palettegen=max_colors=96:stats_mode=diff[p];[y][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" ../docs/demo.gif

# 6. The hero image.
node still.mjs hero.html ../docs/hero.png
```

The soundtrack uses a trimmed and faded excerpt of “Dawn” by Sappheiros. The first bass entrance lands as Self-serve takes over. [Artist](https://sappheiros.bandcamp.com/track/dawn) · [Music provided by BreakingCopyright](https://breakingcopyright.com/song/sappheiros-dawn) · [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
