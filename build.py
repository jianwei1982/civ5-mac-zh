"""Generate a private patch from verified, locally installed files only."""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from opencc import OpenCC

from fonts import generate
from localize import translate
from manage import VERSION
from steam import BASE, BASELINE, GROUPS, LANG, check_fonts, credits
from steam import files as xmls


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_xml(root, path):
    path.parent.mkdir(exist_ok=True, parents=True)
    ET.indent(root)
    ET.ElementTree(root).write(
        path, encoding="utf-8", xml_declaration=True, short_empty_elements=False
    )


def read_zh(path):
    if not path.is_dir():
        raise FileNotFoundError(path)
    data = {}
    for f in xmls(path):
        for r in ET.parse(f).iter("Row"):
            k = r.attrib["Tag"]
            if k in data:
                raise ValueError(f"重复键 {k}")
            data[k] = r.findtext("Text") or ""
    return data


def check(k, v, en):
    if en.strip() and not v.strip():
        raise ValueError("空白译文 " + k)
    params = lambda s: set(re.findall(r"\{@?(\d+)", s))
    if params(v) != params(en) and k != "TXT_KEY_CITYVIEW_CITIZENS_TEXT":
        raise ValueError("参数数量不符 " + k)
    if v.count("{") != v.count("}") or v.count("[") != v.count("]"):
        raise ValueError("标记未闭合 " + k + " " + v[:80])


def build(dest, groups, sources, font_base):
    check_fonts(font_base)
    out = dest / "Assets"
    out.mkdir(parents=True)
    conv = OpenCC("t2s")
    chars = set("简体中文（）…–—±×÷°")
    stats = {}
    for label, en in sorted(groups.items()):
        rel = Path(label)
        depot = GROUPS[label]["depot"]
        zh = read_zh(sources[label]) if depot else {}
        used = set()
        count = 0
        for f in xmls(en):
            root = ET.Element("GameData")
            table = ET.SubElement(root, "Language_ZH_Hant_HK")
            for r in ET.parse(f).iter("Row"):
                k = r.attrib["Tag"]
                value = r.findtext("Text") or ""
                if k in used:
                    raise ValueError("Mac 源重复 " + k)
                used.add(k)
                text = translate(k, value, zh.get(k), conv)
                check(k, text, value)
                chars.update(text)
                row = ET.SubElement(table, "Row", Tag=k)
                ET.SubElement(row, "Text").text = text
                count += 1
            write_xml(root, out / rel / LANG / f.relative_to(en))
        stats[str(rel)] = {
            "source": depot,
            "files": len(xmls(en)),
            "rows": count,
            "supplement": len(used - zh.keys()),
            "omitted": len(zh.keys() - used),
        }
        print(rel, count, flush=True)
        credit = credits(sources[label].parent) if depot else None
        if credit:
            s = conv.convert(credit.read_text(encoding="utf-8-sig"))
            chars.update(s)
            (out / rel / "CIV5Credits_ZH_Hant_HK.txt").write_text(s, encoding="utf-8")
    root = ET.Element("GameData")
    lang = ET.SubElement(ET.SubElement(root, "Languages"), "Row")
    for k, v in [
        ("ID", "9"),
        ("Type", "zh_Hant_HK"),
        ("Name", "简体中文"),
        ("TableName", "Language_ZH_HANT_HK"),
        ("PluralRule", "1"),
        ("UseExtendedFont", "0"),
    ]:
        ET.SubElement(lang, k).text = v
    write_xml(root, out / BASE / "Chinese.xml")
    n = generate(font_base, out, chars)
    manifest = {
        "version": VERSION,
        "target": BASELINE["target"],
        "steam_build": BASELINE["steam_build"],
        "groups": stats,
        "glyphs": n,
        "rows": sum(s["rows"] for s in stats.values()),
        "original_fonts": BASELINE["original_fonts"],
        "files": {str(f.relative_to(out)): sha(f) for f in sorted(out.rglob("*")) if f.is_file()},
    }
    serial = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (dest / "manifest.json").write_text(serial, encoding="utf-8")
    with zipfile.ZipFile(
        dest / "data.zip", "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as z:
        z.writestr("manifest.json", serial)
        for rel in manifest["files"]:
            z.write(out / rel, rel)
    print(f"已生成 {manifest['rows']:,} 条文本，{len(manifest['files'])} 个文件。")
    return dest / "data.zip"
