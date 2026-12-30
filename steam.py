"""Discover Steam libraries and obtain only the depots needed by installed text groups."""

import hashlib
import json
import plistlib
import re
import subprocess
import time
from pathlib import Path

from manage import ASSETS, HOME, fingerprint, require, target

STEAM = HOME / "Steam"
CLIENT = STEAM / "Steam.AppBundle/Steam/Contents/MacOS"
BASE = "Gameplay/XML/NewText"
LANG = "ZH_Hant_HK"
BASELINE = json.loads(Path(__file__).with_name("baseline.json").read_bytes())
GROUPS = BASELINE["groups"]
DEPOTS = {g["depot"] for g in GROUPS.values()} - {None}
MANIFEST = "appmanifest_8930.acf"


def libraries(steam):
    apps = steam / "steamapps"
    yield apps
    vdf = apps / "libraryfolders.vdf"
    if vdf.is_file():
        for raw in re.findall(r'(?im)^\s*"path"\s+"([^"]+)"', vdf.read_text("utf-8")):
            root = Path(raw.replace("\\\\", "\\"))
            if root.is_absolute() and root != steam:
                yield root / "steamapps"


def find_game(steam=STEAM):
    found = set()
    for library in libraries(steam):
        acf = library / MANIFEST
        if not acf.is_file():
            continue
        match = re.search(r'"installdir"\s+"([^"/]+)"', acf.read_text("utf-8"))
        if match and match[1] not in {".", ".."}:
            app = library.resolve() / "common" / match[1] / "Civilization V.app"
            if app.is_dir():
                require(app == app.resolve(), "游戏路径含符号链接，已停止。")
                found.add(app)
    require(found, "没找到 Steam 版《文明 V》。请检查游戏是否已安装，外接库是否已连接。")
    require(len(found) == 1, "找到多个游戏副本。请先在 Steam 中确认使用哪个库。")
    return found.pop()


def check_version(game):
    info = plistlib.loads(target(game, "Contents/Info.plist").read_bytes())
    require(
        info.get("CFBundleIdentifier") == "com.aspyr.civ5xp.steam"
        and info.get("CFBundleShortVersionString") == BASELINE["target"],
        "仅支持 Steam Mac 1.4.2。",
    )
    acf = target(game.parents[2], MANIFEST).read_text("utf-8")
    for key, value in (
        ("appid", "8930"),
        ("buildid", BASELINE["steam_build"]),
        ("StateFlags", "4"),
    ):
        require(
            re.search(r'"' + key + r'"\s+"' + value + '"', acf, re.IGNORECASE),
            "Steam 游戏版本不符或正在更新，请检查版本和下载队列。",
        )
    require(
        not re.search(r'"language"\s+"(?!english")[^"]+"', acf, re.IGNORECASE),
        "请先在 Steam 中将游戏语言设为英语，进入游戏后退出。",
    )


def files(folder):
    return sorted(p for p in folder.rglob("*") if p.suffix.lower() == ".xml")


def credits(root):
    return next((f for f in root.iterdir() if f.name.lower() == "civ5credits_zh_hant_hk.txt"), None)


def group_hash(folder, chinese=False):
    paths = files(folder)
    if chinese and (extra := credits(folder.parent)):
        paths.append(extra)
    sha = hashlib.sha256()

    def key(p):
        return p.relative_to(folder.parent).as_posix().lower()

    for f in sorted(paths, key=key):
        require(f.resolve() == f and f.is_file(), "资源路径异常 " + str(f))
        sha.update(key(f).encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return sha.hexdigest()


def discover(game):
    check_version(game)
    assets = target(game, ASSETS)
    groups = {}
    for folder in sorted(assets.rglob("*")):
        if folder.name.lower() != "en_us" or not folder.is_dir():
            continue
        rel = folder.parent.relative_to(assets).as_posix()
        require(rel in GROUPS and rel not in groups, "遇到未知或重复文本目录 " + rel)
        require(group_hash(folder) == GROUPS[rel]["en"], "原始英文文件不匹配 " + rel)
        groups[rel] = folder
    require(BASE in groups, "找不到原版英文文本。")
    for rel in GROUPS:
        require(not (assets / rel).exists() or rel in groups, "缺少英语文本 " + rel)
    return groups


def check_fonts(assets):
    for name, expected in BASELINE["original_fonts"].items():
        require(fingerprint(target(assets, name)) == expected, "原始字体已更改 " + name)


def sources(groups, roots):
    """Return verified Chinese directories and missing depot IDs, never mix versions."""
    ready, missing = {}, set()
    for rel in groups:
        group = GROUPS[rel]
        depot = group["depot"]
        if depot is None:
            continue
        for root in roots:
            path = root / f"depot_{depot}" / "Assets" / rel / LANG
            if path.is_dir() and group_hash(path, True) == group["zh"]:
                ready[rel] = path
                break
        else:
            missing.add(depot)
    return ready, sorted(missing)


def content_roots(game):
    return list(
        dict.fromkeys(
            (root / "steamapps/content/app_8930").resolve()
            for root in (CLIENT, STEAM, game.parents[3])
        )
    )


def response(line, depot):
    if re.search(
        rb"depot download failed|missing license|no subscription|access denied", line, re.IGNORECASE
    ):
        raise RuntimeError(f"Steam 下载 {depot} 失败。请检查账号许可和网络，不要共享账号或日志。")
    return (
        b"Depot download complete" in line
        and re.search(rb"[/\\]depot_" + str(depot).encode() + rb'(?=["/\\\s]|$)', line) is not None
    )


def download(depot):
    require(depot in DEPOTS, "不支持该资源编号。")
    cli = CLIENT / "steam_osx"
    log = STEAM / "logs/console_log.txt"
    require(cli.is_file() and cli.resolve() == cli, "未找到标准 Steam 客户端。")
    require(
        subprocess.run(
            ["/usr/bin/pgrep", "-x", "steam_osx"], check=False, capture_output=True
        ).returncode
        == 0,
        "请先打开 Steam，登录拥有该游戏的账号。",
    )
    print(f"正在请求 Steam 资源 {depot}，请保持客户端在线…", flush=True)
    offset = log.stat().st_size if log.exists() else 0
    command = [str(cli), "-console", "+download_depot", "8930", str(depot)]
    subprocess.run(
        command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=45
    )
    stop = time.monotonic() + 2700
    pending = b""
    # Only inspect messages appended since this request. Never print or copy the log.
    while time.monotonic() < stop:
        if log.is_file():
            if log.stat().st_size < offset:
                offset, pending = 0, b""
            with log.open("rb") as f:
                f.seek(offset)
                data = f.read(262144)
                offset = f.tell()
            *lines, pending = (pending + data).split(b"\n")
            for line in lines:
                if response(line, depot):
                    return
            pending = pending[-4096:]
        time.sleep(1)
    raise RuntimeError(f"未收到 Steam 对 {depot} 的完成通知。请等下载完成后重试。")


def acquire(groups, roots, missing):
    for depot in missing:
        download(depot)
        _, still_missing = sources(groups, roots)
        require(depot not in still_missing, f"资源 {depot} 版本或内容不匹配，已停止。")
    ready, missing = sources(groups, roots)
    require(not missing, "缺少校验通过的 Steam 资源 " + str(missing))
    return ready
