# Recording the demo GIF

Aim for 15 to 20 seconds. People decide in the first three whether to keep watching.

## Before you record

1. Open https://deleteyourgithub.pages.dev and roast `octocat` in the **Savage** tone once. It is then
   saved, so it opens in about a second while recording instead of 10 to 30.
2. Reload the page, so the form is empty.
3. Make the browser window about 1280 × 800, hide the bookmarks bar and use dark mode. The green
   squares stand out more.
4. Click the username field, so you can start typing right away.

## What to do

| Seconds | Action | Why |
| --- | --- | --- |
| 0–2 | Hold still on the start page | Title and wall register |
| 2–5 | Type `octocat`, click **Savage**, click **Roast this profile** | Shows how little it needs |
| 5–8 | The result appears. Hold on the score and squares | The payoff |
| 8–12 | Scroll slowly to the roast. Stop on a line with a number in it | The laugh |
| 12–15 | Open **Evidence** under that line | What makes this project different |
| 15–18 | Scroll to the fixes, open one, tick one off | Useful, not just funny |
| 18–20 | Scroll back up to the share link and stop | Ends on something to click |

Move the mouse slowly and pause after each step. If something goes wrong, just start over.

## Record and convert (Linux)

1. On GNOME, press `Print Screen`, choose the video icon, select the browser window's area and start.
   Stop it from the top bar. The video lands in `Videos/Screencasts`.
2. Install ffmpeg if you don't have it:

   ```bash
   sudo apt install ffmpeg
   ```

3. Convert it from the project folder. Put your video's path in place of `recording.webm`:

   ```bash
   ffmpeg -i recording.webm -vf "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=96[p];[b][p]paletteuse=dither=bayer:bayer_scale=4" docs/demo.gif
   ```

4. Keep it under 10 MB, so it loads quickly on GitHub. Too big? Lower `fps` to 10 or `scale` to 800.
5. In `README.md`, replace `docs/screenshot.jpg` with `docs/demo.gif`.
