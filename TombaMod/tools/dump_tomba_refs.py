"""Unpack Tomba!'s sprites and sounds into TombaMod/references/ so the user can browse them and pick frames/sounds
for the mod. Everything written is Tomba!'s own data: for personal reference only, never share or commit it.

  python -I dump_tomba_refs.py [<Tomba! folder>]      (Dump_Tomba_References.bat runs this)

Writes:
  sprites/frame_banks/<file>/NNN.png + _sheet.png
        every per-frame bank on the disc (format: tomba_bank.py), each different bank once. There are two, both
        Tomba (2026-12-07): AREA01_A007.000 (358 frames, the one the mod uses; every area carries a copy) and
        AREA02_D305.000 (127 smaller frames, probably Tomba further from the camera). Drawn the way the mod draws
        him: neighbour scraps removed, green pants.
  sprites/pages/<file>.png      every other .GAM picture page at its real width (256 rows; 4bpp in CLUT01 row 0, so
                                only Tomba's own art has the right colours; 8bpp pages as <file>_8bpp_gray.png),
                                plus <file>_timN.png for the TIM images inside each area's A0xx container, in
                                their own palette. D*.GAM files are map/script tables, not pictures: skipped.
  sprites/palettes/<file>.png   every CLUT*.GAM as swatches, one numbered row of 16 colours per CLUT row
  audio/wvd/<file>/NN.wav        each sample of every /SOUND/*.WVD sound bank (PS1 ADPCM, decoded)
  audio/seq/*.SEQ                the music sequences, raw (PS1 SEQ, not converted)
  audio/ost/*.wav                the PC release's soundtrack (assets/ost.pak)
  audio/sfx/*.wav                the PC release's menu sounds (assets/sfx)
  museum/art/<category>/...png   the SE museum gallery (assets/museum/museum.pak, a zip), folders kept
  museum/videos/<t_df|t_h>/*.ogv the SE museum videos; museum/meta.xml = the gallery index

  Third argument picks one part: all (default), sprites, audio or museum.

Does not: convert the SEQ music to MIDI, dump assets/musicplayer.pak (1 GB of alternate arrangements; open it as a
zip yourself) or the MOVIE/*.STR video audio, or touch anything outside TombaMod/references/.

WVD sound banks (read 2026-12-07 from the 52 files): u32 0xC, u32 tail offset, u32 file size, then at 0xC a table of
u32 offsets relative to 0xC (first value = the table's own length, 8 or 0xC) giving 1-2 data chunks; the tail
(tail offset .. size) is a tone table (not decoded). A chunk is PS1 ADPCM ("VAG"): 16-byte blocks, byte 0 =
filter << 4 | shift, byte 1 = flags (bit 0 = sample end), 14 bytes = 28 4-bit samples. The playback rate is set per
tone by that table, so every WAV is written at SAMPLE_RATE and may sound too high or too low.
"""
import hashlib
import os
import shutil
import struct
import sys
import wave
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tomba_bank   # noqa: E402
import tomba_disc   # noqa: E402

TOMBA = r"F:\Program Files (x86)\Steam\steamapps\common\Tomba!"
OUT = os.path.join(os.path.dirname(HERE), "references")
GREEN_PANTS_ROW = 16        # CLUT01 row of his default green pants (NOTES/tomba-mod.md "Palette")
BACKGROUND = (40, 40, 60, 255)

# PS1 SPU ADPCM prediction filters (the documented SPU coefficient table, x/64)
VAG_FILTERS = [(0, 0), (60, 0), (115, -52), (98, -55), (122, -60)]
VAG_BLOCK = 16
SAMPLE_RATE = 22050         # a common PS1 rate; the real one is per tone (see the module doc)
VAG_PADDING = 7             # flags 7 = a filler block (bytes 0x77) between samples, not sound
PAGE_ROWS = 256             # every picture GAM is a 256-row PS1 texture page (see page_layout)
PAGE_SIZE_STEP = 32 * 1024  # ... so its size is a multiple of 32 KB (64 px of 4bpp x 256 rows)
MIN_4BPP_EQUAL_NIBBLES = 0.22   # 4bpp pages measured 0.27-0.75, 8bpp 0.03-0.19 (work/gam_survey.txt, 2026-12-08)
PALETTE_FILE_SIZE = 512    # 256 PS1 15-bit colours: one 8bpp palette, or 16 rows of 4bpp colours
PALETTE_LOOKAHEAD = 3       # how many following files may be the page's palette
MIN_VAG_SHARE = 0.9        # a chunk counts as ADPCM if at least this share of its blocks has a valid header


def save(img, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)


def safe_name(path):
    return path.strip("/").replace("/", "_")


# ---------- sprites ----------

def frame_image(w, h, px, colour):
    from PIL import Image
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.putdata([colour(v) if v else (0, 0, 0, 0) for v in px])
    return img


def dump_bank(name, entries, tomba_body, tomba_pants, is_tomba):
    """Per-frame PNGs and a numbered contact sheet for one bank."""
    from PIL import Image, ImageDraw
    folder = os.path.join(OUT, "sprites", "frame_banks", name)
    frames = []
    for k, e in enumerate(entries):
        try:
            w, h, px = tomba_bank.entry_pixels(e)
        except (ValueError, IndexError):
            frames.append(None)
            continue
        if is_tomba and any(px):
            px = tomba_bank.split_pants(w, h, tomba_bank.clean(w, h, px))
        img = frame_image(w, h, px, lambda v: tomba_bank.colour_of(v, tomba_body, tomba_pants))
        save(img, os.path.join(folder, "%03d.png" % k))
        frames.append(img)
    cols = 20
    cw = max([f.width for f in frames if f] + [16]) + 4
    ch = max([f.height for f in frames if f] + [16]) + 14
    sheet = Image.new("RGBA", (cols * cw, (len(frames) + cols - 1) // cols * ch), BACKGROUND)
    draw = ImageDraw.Draw(sheet)
    for k, f in enumerate(frames):
        x, y = k % cols * cw, k // cols * ch
        draw.text((x + 1, y), str(k), fill=(255, 255, 0, 255))
        if f:
            sheet.alpha_composite(f, (x + 2, y + ch - f.height - 1))    # feet on the cell's floor
    sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST)
    save(sheet, os.path.join(folder, "_sheet.png"))
    return sum(1 for f in frames if f)


def page_layout(data):
    """(row stride in bytes, bits per pixel) of a GAM picture page, or None if it is not one.

    Found 2026-12-08 (tools/survey_gams.py, checked by eye): every picture GAM is a PS1 texture page 256 rows tall,
    so its size is a 32 KB multiple and its row stride is size / 256 (512 px pages are the exception, not the rule:
    AREA01/B000 is 1536 px). 4bpp art repeats colours between neighbouring pixels, so many bytes have equal nibbles;
    8bpp pages (backgrounds, title art) score far lower. Non-pictures (D*.GAM map/script tables, CLUTs) are not
    32 KB multiples, except AREA00/D003, which the name rule catches."""
    if len(data) % PAGE_SIZE_STEP or len(data) < PAGE_SIZE_STEP:
        return None
    nonzero = [b for b in data[::3] if b]
    if not nonzero:
        return None     # an all-zero page: nothing to see
    equal_nibbles = sum(1 for b in nonzero if b & 15 == b >> 4) / len(nonzero)
    return len(data) // PAGE_ROWS, 4 if equal_nibbles >= MIN_4BPP_EQUAL_NIBBLES else 8


def page_image(data, stride, bpp, colours):
    """4bpp in the first 16 of `colours`; 8bpp in all 256 of them, or in grey when `colours` has fewer."""
    from PIL import Image
    h = len(data) // stride
    if bpp == 8:
        if len(colours) < 256:
            return Image.frombytes("L", (stride, h), bytes(data[:h * stride])).convert("RGBA")
        rgb = [BACKGROUND] + [tomba_bank.rgba(c) for c in colours[1:256]]
        img = Image.new("RGBA", (stride, h))
        img.putdata([rgb[b] for b in data[:h * stride]])
        return img
    img = Image.new("RGBA", (stride * 2, h))
    rgb = [BACKGROUND] + [tomba_bank.rgba(c) for c in colours[1:]]
    pix = []
    for b in data[:h * stride]:
        pix += (rgb[b & 15], rgb[b >> 4])
    img.putdata(pix)
    return img


def following_palette(disc, path):
    """The 256 PS1 colours of the first 512-byte file among the next PALETTE_LOOKAHEAD files in the same folder, or
    None. SYSTEM pages are followed by such a file (A00000.GAM -> A00001.000, A00012.000 -> A00013.000; noted
    2026-12-07 for the GAMs, assumed for the raw .000 pages 2026-12-08: check each page's colours by eye)."""
    folder = path.rsplit("/", 1)[0] + "/"
    names = sorted(p for p in disc.files if p.startswith(folder) and "/" not in p[len(folder):])
    at = names.index(path)
    for candidate in names[at + 1:at + 1 + PALETTE_LOOKAHEAD]:
        if disc.files[candidate][1] == PALETTE_FILE_SIZE:
            return list(struct.unpack("<256H", disc.read(candidate)))
    return None


def tim_images(data):
    """The PS1 TIM images packed in a per-area A0xx container, as (index, PIL image) in their own palette row 0.

    Container (found 2026-12-08, AREA01/A008): u32 offsets from +0, the first = the table's length; each chunk up to
    the next offset is either a nested GAM holding a TIM (magic 0x10, flags bit 3 = has CLUT, bits 0-1 = 0/1/2 for
    4/8/16 bpp; CLUT and image blocks = u32 length, u16 x, y, w, h) or a raw table (skipped). Returns [] if `data`
    is not such a container."""
    from PIL import Image
    if len(data) < 8:
        return []
    table_len = struct.unpack_from("<I", data, 0)[0]
    if table_len % 4 or not 4 <= table_len <= 64 or table_len >= len(data):
        return []
    offsets = list(struct.unpack_from("<%dI" % (table_len // 4), data, 0)) + [len(data)]
    if any(a >= b for a, b in zip(offsets, offsets[1:])):
        return []
    images = []
    for k, (start, end) in enumerate(zip(offsets, offsets[1:])):
        chunk = data[start:end]
        if chunk[:3] != b"GAM":
            continue
        tim = tomba_disc.gam_unpack(chunk)
        magic, flags = struct.unpack_from("<II", tim, 0)
        if magic != 0x10 or flags & 3 != 0:     # only 4bpp TIMs seen so far; anything else is reported, not drawn
            print("  skip TIM %d (flags %d)" % (k, flags))
            continue
        pos, colours = 8, None
        if flags & 8:
            clut_len = struct.unpack_from("<I", tim, pos)[0]
            colours = list(struct.unpack_from("<16H", tim, pos + 12))
            pos += clut_len
        _, _, _, w16, h = struct.unpack_from("<I4H", tim, pos)
        stride = w16 * 2    # w is counted in 16-bit VRAM units: 4 px of 4bpp
        pixels = tim[pos + 12:pos + 12 + stride * h]
        images.append((k, page_image(pixels, stride, 4, colours or [0] * 16)))
    return images


def palette_image(clut):
    from PIL import Image, ImageDraw
    rows = len(clut) // 32
    img = Image.new("RGBA", (40 + 16 * 12, rows * 12), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    for r in range(rows):
        for i, c in enumerate(tomba_disc.ps1_colours(clut, r)):
            draw.rectangle((40 + i * 12, r * 12, 50 + i * 12, r * 12 + 10), fill=tomba_bank.rgba(c))
        draw.text((1, r * 12), str(r), fill=(255, 255, 0, 255))
    return img


def dump_sprites(disc):
    body, pants = tomba_bank.palettes(TOMBA, 0, GREEN_PANTS_ROW)
    seen = {}
    banks = pages = palettes = 0
    pages_dir = os.path.join(OUT, "sprites", "pages")
    if os.path.isdir(pages_dir):    # our own output only: clear it so pages drawn by older rules do not linger
        for old in os.listdir(pages_dir):
            if old.endswith(".png"):
                os.remove(os.path.join(pages_dir, old))
    for path in sorted(disc.files):
        name = path.rsplit("/", 1)[-1]
        if name.endswith(".GAM"):
            try:
                data = disc.gam(path)
            except Exception as e:      # noqa: BLE001 - a file that is not GAM-packed after all: skip, say so
                print("  skip %s (%s)" % (path, e))
                continue
        elif path.startswith(("/AREA", "/SYSTEM")) and not name.endswith((".STR", ".XA")):
            data = disc.read(path)
        else:
            continue
        digest = hashlib.sha1(data).hexdigest()
        if digest in seen:
            continue
        seen[digest] = path
        out_name = safe_name(path).rsplit(".", 1)[0] if name.endswith(".GAM") else safe_name(path)
        if tomba_bank.is_bank(data):
            entries = tomba_bank.entries(data)
            is_tomba = True     # both distinct banks on the disc (A007 and the smaller D305) are Tomba's
            n = dump_bank(out_name, entries, body, pants, is_tomba)
            print("  bank %s: %d frames%s" % (path, n, " (Tomba)" if is_tomba else ""))
            banks += 1
        elif name.startswith("CLUT") and name.endswith(".GAM"):
            save(palette_image(data), os.path.join(OUT, "sprites", "palettes", out_name + ".png"))
            palettes += 1
        elif not name.startswith("D"):     # D*.GAM: map / script tables, no pixels
            layout = page_layout(data)
            if layout:
                # raw .000 pages too (SYSTEM enemies, items, menus; added 2026-12-08), in the palette file that
                # follows them if there is one, else Tomba's colours (4bpp) or grey (8bpp)
                stride, bpp = layout
                colours = following_palette(disc, path) or body
                suffix = "" if bpp == 4 or len(colours) >= 256 else "_8bpp_gray"
                save(page_image(data, stride, bpp, colours), os.path.join(pages_dir, out_name + suffix + ".png"))
                pages += 1
                continue
            if not name.endswith(".GAM"):
                continue
            for k, img in tim_images(data):
                tim_digest = hashlib.sha1(img.tobytes()).hexdigest()
                if tim_digest in seen:      # every area's container repeats the same 3 weapon images: write each once
                    continue
                seen[tim_digest] = path
                save(img, os.path.join(pages_dir, "%s_tim%d.png" % (out_name, k)))
                pages += 1
    print("sprites: %d frame banks, %d pages, %d palettes" % (banks, pages, palettes))


# ---------- audio ----------

def vag_like(chunk):
    blocks = len(chunk) // VAG_BLOCK
    good = sum(1 for o in range(0, blocks * VAG_BLOCK, VAG_BLOCK)
               if chunk[o] >> 4 < len(VAG_FILTERS) and chunk[o] & 15 <= 12 and chunk[o + 1] <= 7)
    return blocks and good / blocks >= MIN_VAG_SHARE


def vag_samples(chunk):
    """[[16-bit samples]] of a chunk, one list per sample (split at the end flag)."""
    out, cur, s1, s2 = [], [], 0, 0
    for o in range(0, len(chunk) // VAG_BLOCK * VAG_BLOCK, VAG_BLOCK):
        head, flags = chunk[o], chunk[o + 1]
        if flags == VAG_PADDING:
            continue
        f0, f1 = VAG_FILTERS[min(head >> 4, len(VAG_FILTERS) - 1)]
        shift = head & 15
        for b in chunk[o + 2:o + VAG_BLOCK]:
            for nib in (b & 15, b >> 4):
                d = (nib << 12) - (nib >> 3 << 16)          # sign-extend the nibble into bits 12-15
                s = (d >> shift) + (s1 * f0 + s2 * f1 + 32) // 64
                s = max(-32768, min(32767, s))
                cur.append(s)
                s1, s2 = s, s1
        if flags & 1:                                        # end of this sample
            if any(cur):
                out.append(cur)
            cur, s1, s2 = [], 0, 0
    if any(cur):
        out.append(cur)
    return out


def write_wav(path, samples, rate=SAMPLE_RATE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<%dh" % len(samples), *samples))


def wvd_chunks(data):
    """The data chunks of a WVD (see the module doc)."""
    tail = struct.unpack_from("<I", data, 4)[0]
    table_len = struct.unpack_from("<I", data, 0xC)[0]
    rel = struct.unpack_from("<%dI" % (table_len // 4), data, 0xC)
    bounds = [0xC + r for r in rel] + [tail]
    return [data[a:b] for a, b in zip(bounds, bounds[1:]) if 0xC <= a < b <= len(data)]


def dump_audio(disc):
    wav_count = 0
    for path in sorted(p for p in disc.files if p.startswith("/SOUND/")):
        name = path.rsplit("/", 1)[-1]
        data = disc.read(path)
        if name.endswith(".SEQ"):
            os.makedirs(os.path.join(OUT, "audio", "seq"), exist_ok=True)
            with open(os.path.join(OUT, "audio", "seq", name), "wb") as f:
                f.write(data)
            continue
        if not name.endswith(".WVD"):
            continue
        n = 0
        for c, chunk in enumerate(wvd_chunks(data)):
            if not vag_like(chunk):
                print("  %s chunk %d: not ADPCM, skipped" % (name, c))
                continue
            for s in vag_samples(chunk):
                write_wav(os.path.join(OUT, "audio", "wvd", name[:-4], "%d_%02d.wav" % (c, n)), s)
                n += 1
        wav_count += n
        print("  %s: %d samples" % (name, n))
    assets = os.path.join(TOMBA, "assets")
    ost = os.path.join(assets, "ost.pak")
    if os.path.isfile(ost):
        with zipfile.ZipFile(ost) as z:
            for info in z.infolist():
                target = os.path.join(OUT, "audio", "ost", os.path.basename(info.filename))
                if info.is_dir() or not os.path.basename(info.filename):
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with z.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
        print("  ost.pak extracted")
    sfx = os.path.join(assets, "sfx")
    if os.path.isdir(sfx):
        os.makedirs(os.path.join(OUT, "audio", "sfx"), exist_ok=True)
        for f in os.listdir(sfx):
            shutil.copyfile(os.path.join(sfx, f), os.path.join(OUT, "audio", "sfx", f))
    print("audio: %d WVD samples" % wav_count)


def copy_if_changed(open_source, size, target):
    """Copy unless target already has this size: the museum is ~800 MB and Z: is a slow cloud disk."""
    if os.path.isfile(target) and os.path.getsize(target) == size:
        return False
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open_source() as src, open(target, "wb") as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    return True


def dump_museum():
    """The SE's museum (Extras > Museum): assets/museum/museum.pak is a plain zip of the gallery PNGs (404 files,
    2026-12-14: OfficialArtwork, DevDocs, KeyArt, BoxArts, Manuals, Adverts), Videos/<t_df|t_h>/*.ogv are the
    interview/documentary videos (meta.xml names them .mp4; the files are .ogv), meta.xml is the gallery index.
    The other folders under assets/museum are empty in this release."""
    museum = os.path.join(TOMBA, "assets", "museum")
    pak = os.path.join(museum, "museum.pak")
    if not os.path.isfile(pak):
        print("museum: %s not found, skipped" % pak)
        return
    art_root = os.path.join(OUT, "museum", "art")
    copied = total = 0
    with zipfile.ZipFile(pak) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            # zip entries are untrusted paths: keep only plain name parts so nothing lands outside art_root
            parts = [p for p in info.filename.replace("\\", "/").split("/") if p not in ("", ".", "..")]
            if not parts:
                continue
            total += 1
            copied += copy_if_changed(lambda i=info: z.open(i), info.file_size, os.path.join(art_root, *parts))
    print("  museum art: %d files (%d new)" % (total, copied))
    videos = os.path.join(museum, "Videos")
    n = 0
    for folder, _, files in os.walk(videos):
        for name in files:
            source = os.path.join(folder, name)
            rel = os.path.relpath(source, videos)
            copy_if_changed(lambda s=source: open(s, "rb"), os.path.getsize(source),
                            os.path.join(OUT, "museum", "videos", rel))
            n += 1
    print("  museum videos: %d files" % n)
    meta = os.path.join(museum, "meta.xml")
    if os.path.isfile(meta):
        shutil.copyfile(meta, os.path.join(OUT, "museum", "meta.xml"))


README = """Tomba! reference dump - made by TombaMod/Dump_Tomba_References.bat from your own copy of Tomba!.
This is the game's own art and sound: for finding frames and sounds for the mod only. Never share, upload or
commit this folder.

sprites/frame_banks/<file>/_sheet.png   numbered contact sheet; NNN.png = frame NNN (the number the mod uses).
    AREA01_A007.000 is Tomba's main bank (the one the mod uses); AREA02_D305.000 is a smaller Tomba.
sprites/pages/      the game's picture pages at their real width (4bpp in Tomba's palette, so other objects' colours are
                    wrong; *_8bpp_gray = 8bpp pages in grey; *_timN = small images in their own colours)
sprites/palettes/   the colour tables (CLUT01 row 0 = Tomba, 16/32/.../112 = pants colours, 128 = greyscale)
audio/wvd/<bank>/C_NN.wav   sound-bank samples (chunk C, sample NN). Played at 22050 Hz: the game's own rate
    per sound is in a table not decoded yet, so some sound too high or too low.
audio/seq/          music sequences, raw PS1 SEQ files
audio/ost/          the PC release's soundtrack WAVs
audio/sfx/          the PC release's menu sounds
museum/art/         the Special Edition museum gallery PNGs (official art, design docs, box art, manuals, adverts)
museum/videos/      the Special Edition museum videos (.ogv; plays in VLC, mpv or Firefox)
museum/meta.xml     the museum's own index of the gallery
"""


def main(argv):
    global TOMBA
    if len(argv) > 1:
        TOMBA = argv[1]
    if not os.path.isdir(TOMBA):
        print("Tomba! folder not found: %s" % TOMBA)
        return 2
    disc = tomba_disc.TombaDisc(TOMBA)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "README.txt"), "w", encoding="utf-8") as f:
        f.write(README)
    only = argv[2] if len(argv) > 2 else "all"
    if only in ("all", "sprites"):
        dump_sprites(disc)
    if only in ("all", "audio"):
        dump_audio(disc)
    if only in ("all", "museum"):
        dump_museum()
    print("done -> %s" % OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
