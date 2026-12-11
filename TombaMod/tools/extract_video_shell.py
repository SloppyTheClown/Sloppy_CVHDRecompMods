"""Cut the Yellow Evil Pig's seashell spin frames out of the user's own capture of the boss fight.

Why from video: in Tomba! the shell is a textured 3D model (the AREA14 boss pages hold only grainy texture tiles,
checked v37: AREA14_B*, B401, B002 tornado, B202 swirl), so there is no sprite sheet to pull; the capture shows it.

What it does: grabs four 60 fps frames of one spin cycle (the shell's pose repeats every 8 video frames = 0.133 s, so
2 video frames apart = a quarter turn; the 4th pose shows the opening), boxes the game area down to the PS1's 320x240
grid (1920x1080 capture: game area x 240..1680, y 36..1044 = 4.5 x 4.2 video px per PS1 px), keeps the shell blob
(low-saturation pink-grey) and writes references/sprites/video/yellow_shell_<k>.png (RGBA, PS1 px, faces right).

Run (only when re-cutting; the build reads the PNGs):
    python -I tools/extract_video_shell.py <TombaYellowBossAttack.mp4>
Needs ffmpeg in PATH. It does not touch the mod or the build. The PNGs are game imagery: keep them out of any
public repo, like the page dumps beside them.
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "..", "references", "sprites", "video")
CYCLE_START_S = 8.3166  # frame 32 of the 7.8 s extract (work/v37_ref/yellow/crops_sheet.png row 2: no seaweed behind)
POSE_STEP_FRAMES = 2    # 60 fps frames per quarter turn (pose repeats every 8)
POSES = 4
GAME_X0, GAME_X1, GAME_Y0, GAME_Y1 = 240, 1680, 36, 1044   # the 4:3 picture inside the 1920x1080 capture
PS1_W, PS1_H = 320, 240
# where the shell is during this cycle, PS1 px (tracked: video x 640..920, y 400..510, work/v37_ref/yellow/track.txt);
# keeps the HUD, the boss's staff and Tomba out of the blob search
SEARCH_X0, SEARCH_Y0, SEARCH_X1, SEARCH_Y1 = 80, 82, 170, 118


def shell_mask(rgb):
    """Low-saturation pink-grey pixels (the shell); Tomba's pink is saturated, the boss yellow, the water dark blue."""
    a = rgb.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(axis=2), a.min(axis=2)
    mask = (mx > 100) & ((mx - mn) < 75) & (g <= r) & (g <= b + 10)
    window = np.zeros_like(mask)
    window[SEARCH_Y0:SEARCH_Y1, SEARCH_X0:SEARCH_X1] = True
    mask = ndimage.binary_closing(mask & window, iterations=1)
    lab, n = ndimage.label(mask)
    if n == 0:
        raise SystemExit("no shell found in the frame")
    sizes = ndimage.sum(mask, lab, range(1, n + 1))
    blob = lab == int(np.argmax(sizes)) + 1
    return ndimage.binary_fill_holes(blob)


def main():
    if len(sys.argv) != 2 or not os.path.isfile(sys.argv[1]):
        raise SystemExit("usage: extract_video_shell.py <TombaYellowBossAttack.mp4>")
    os.makedirs(OUT_DIR, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(POSES):
            t = CYCLE_START_S + k * POSE_STEP_FRAMES / 60
            png = os.path.join(tmp, "f%d.png" % k)
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "%.4f" % t, "-i", sys.argv[1],
                            "-frames:v", "1", png], check=True)
            game = Image.open(png).convert("RGB").crop((GAME_X0, GAME_Y0, GAME_X1, GAME_Y1))
            small = np.asarray(game.resize((PS1_W, PS1_H), Image.BOX))
            mask_small = shell_mask(small)
            ys, xs = np.nonzero(mask_small)
            box = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
            rgba = np.zeros((box[3] - box[1], box[2] - box[0], 4), dtype=np.uint8)
            rgba[..., :3] = small[box[1]:box[3], box[0]:box[2]]
            rgba[..., 3] = mask_small[box[1]:box[3], box[0]:box[2]] * 255
            out = os.path.join(OUT_DIR, "yellow_shell_%d.png" % k)
            Image.fromarray(rgba, "RGBA").save(out)
            print("pose %d at %.3f s: %dx%d PS1 px -> %s" % (k, t, rgba.shape[1], rgba.shape[0], out))


if __name__ == "__main__":
    main()
