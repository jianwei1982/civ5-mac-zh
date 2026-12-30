"""Civ V Mac glyph sheets. Layout adapted from weixu-cestbon (MIT, see LICENSE)."""

import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.ttLib import TTCollection, TTFont
from PIL import Image, ImageFont

SIZES = (14, 16, 18, 20, 22, 24)
DIM = 2048
FONTDIR = Path("UI/Fonts/Tw Cent MT")


def local_fonts():
    # macOS may keep PingFang in a downloaded system font asset instead of /Fonts.
    system = Path("/System/Library/Fonts")
    assets = Path("/System/Library/AssetsV2")
    candidates = [
        system / "PingFang.ttc",
        *sorted(assets.glob("com_apple_MobileAsset_Font*/*.asset/AssetData/PingFang.ttc")),
    ]
    chosen = []
    for path in candidates:
        if not path.is_file():
            continue
        with TTCollection(path, lazy=True) as collection:
            for i, font in enumerate(collection):
                if font["name"].getDebugName(6) == "PingFangSC-Regular":
                    chosen.append((path, i))
                    break
        if chosen:
            break
    if not chosen:
        raise RuntimeError("没有找到苹方简体常规体。请在「字体册」中确认字体可用。")
    chosen.extend(
        [
            (system / "Hiragino Sans GB.ttc", 0),
            (system / "Helvetica.ttc", 0),
            (system / "Supplemental/Arial Unicode.ttf", 0),
            (system / "Apple Symbols.ttf", 0),
        ]
    )
    for name, face in chosen:
        if name.is_file():
            with TTFont(name, fontNumber=face, lazy=True) as f:
                yield str(name), face, set(f.getBestCmap())


def draw_sheet(folder, size, chars, fonts, choices):
    # Pack variable-width glyphs, preserving a transparent gutter for texture sampling.
    prefix = "TwCenMT" + str(size)
    tex = prefix + "CJK.dds"
    root = ET.Element("glyphgen")
    textures = ET.SubElement(root, "textures", width=str(DIM), height=str(DIM))
    ET.SubElement(
        textures, "texture", name="", src=tex, allowcolor="1", alloweffects="1", inuse="1"
    )
    styles = ET.SubElement(root, "styles", count="6")
    for label in ("", "Base", "Shadow", "Stroke", "Soft", "SoftShadow"):
        layers = ET.SubElement(ET.SubElement(styles, "style", name=label), "layers", count="1")
        ET.SubElement(layers, "layer", tex="")
    asc = round(size * 0.8)
    table = ET.SubElement(
        root,
        "glyphs",
        fudgeadv="0",
        ascadj="2",
        spacing="2",
        count=str(len(chars)),
        height=str(size),
        ascent=str(asc),
        descent=str(size - asc),
    )
    # Civ V samples outside the reported box to draw effects. Keep nearby glyphs out.
    mask = Image.new("L", (DIM, DIM))
    faces = [
        ImageFont.truetype(
            path, round(size * 0.88), index=face, layout_engine=ImageFont.Layout.BASIC
        )
        for path, face, _ in fonts
    ]
    edge, gap = 8, 10
    x = y = edge
    line = 0
    for ch in chars:
        face = faces[choices[ch]]
        raw, (left, top) = face.getmask2(ch, mode="L", anchor="ls")
        advance = max(1, round(face.getlength(ch)))
        box = raw.getbbox()
        w = h = 0
        if box:
            piece = Image.frombytes("L", raw.size, bytes(raw)).crop(box)
            w, h = piece.size
            left += box[0]
            top += box[1]
            if x + w + edge > DIM:
                x, y, line = edge, y + line + gap, 0
            if y + h + edge > DIM:
                raise ValueError(f"{size} 字号超出图集容量")
            mask.paste(piece, (x, y))
            line = max(line, h)
        else:
            if not ch.isspace() and ch not in "\xad\u200b\u200e\u200f":
                raise ValueError(f"{size} 缺少字形 {ch!r}")
            left = top = 0
        attrs = {
            "ch": ord(ch),
            "u": x if w else 0,
            "v": y if h else 0,
            "width": w,
            "height": h,
            "a": left,
            "b": advance,
            "c": 0,
            "originx": left,
            "originy": -top,
        }
        ET.SubElement(table, "glyph", {k: str(v) for k, v in attrs.items()})
        x += w + gap
    ET.SubElement(root, "imports", count="0")
    ET.indent(root)
    ET.ElementTree(root).write(folder / (prefix + ".ggxml"), encoding="UTF-8", xml_declaration=True)
    img = Image.new("RGBA", mask.size, "white")
    img.putalpha(mask)
    img.save(folder / tex, format="DDS", pixel_format="DXT5")
    # Test the actual compressed texture including small punctuation.
    with Image.open(folder / tex) as dds:
        alpha = dds.getchannel("A")
        for g in table:
            x, y, w, h = (int(g.get(a)) for a in ("u", "v", "width", "height"))
            if w and not alpha.crop((x, y, x + w, y + h)).getbbox():
                raise ValueError(f"透明字形 {g.get('ch')}")
            if w:
                for rect in [
                    (x - 7, y - 7, x + w + 7, y),
                    (x - 7, y + h, x + w + 7, y + h + 7),
                    (x - 7, y, x, y + h),
                    (x + w, y, x + w + 7, y + h),
                ]:
                    if alpha.crop(rect).getbbox():
                        raise ValueError(f"字形边界污染 {g.get('ch')}")


def generate(assets, dest, chars):
    folder = dest / FONTDIR
    folder.mkdir(parents=True, exist_ok=True)
    for f in (assets / FONTDIR).glob("TwCenMT*.ggxml"):
        chars.update(chr(int(g.get("ch"))) for g in ET.parse(f).iter("glyph"))
    chars.update(chr(n) for n in range(32, 127))
    chars = sorted(c for c in chars if ord(c) >= 32 and c not in "\ufeff\x7f")
    fonts = list(local_fonts())
    choices = {
        c: next((i for i, (_, _, codes) in enumerate(fonts) if ord(c) in codes), None)
        for c in chars
    }
    missing = [c for c, i in choices.items() if i is None or ord(c) > 0xFFFF]
    if missing:
        raise ValueError(f"检查未覆盖字符 {missing!r}")
    print(f"每档 {len(chars)} 个字形，首选 {Path(fonts[0][0]).name} #{fonts[0][1]}", flush=True)
    for size in SIZES:
        draw_sheet(folder, size, chars, fonts, choices)
        print(f"{size}px DXT5 已回读", flush=True)
    return len(chars)
