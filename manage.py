"""Steam Mac Civ V localization manager. Uses only the Python standard library."""

import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

VERSION = "0.002"
HOME = Path.home() / "Library/Application Support"
USER = HOME / "Sid Meier's Civilization 5"
STORE = HOME / "Civ5MacZH"
ASSETS = Path("Contents/Assets/Assets")
LANG = re.compile(rb"(?im)^([ \t]*Language[ \t]*=[ \t]*)([A-Za-z_]+)(?=[ \t\r]*(?:$|;))")
ZH = b"zh_Hant_HK"


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(path):
    require(not path.is_symlink(), "发现符号链接，已停止 " + str(path))
    return digest(path.read_bytes()) if path.exists() else None


def target(base, name):
    p = base / name
    require(
        not Path(name).is_absolute()
        and ".." not in Path(name).parts
        and p.resolve() == p
        and not p.is_symlink(),
        "路径异常 " + str(p),
    )
    return p


def commit(path, data, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as fh:
        tmp = Path(fh.name)
        try:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
            tmp.chmod(mode)
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()


def record(path, obj):
    commit(path, (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode(), 0o600)


def current_lang(data):
    options = LANG.findall(data)
    require(len(options) == 1, "未找到唯一的 Language 项。请先启动原版进入游戏并正常退出。")
    return options[0][1]


def language(data, value):
    current_lang(data)
    return LANG.sub(lambda match: match[1] + value, data)


def verify_stopped():
    p = subprocess.run(
        ["/usr/bin/pgrep", "-ix", "Civilization V|AppBundleExe"], check=False, capture_output=True
    )
    require(p.returncode == 1, "请完全退出《文明 V》和启动器再操作。Steam 可以保持运行。")


def stamp():
    return datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")


class Manager:
    def __init__(self, game, user, store, payload, checksum):
        self.game = game
        self.assets = target(game, str(ASSETS))
        self.user = user
        self.config = target(user, "config.ini")
        self.cache = target(user, "cache")
        self.store = store
        self.active = target(store, "active.json")
        self.payload = payload
        self.checksum = checksum

    def state(self):
        require(self.active.is_file(), "暂未安装。")
        state = json.loads(self.active.read_bytes())
        require(
            state["game"] == str(self.game)
            and state["version"] in {"0.001", VERSION}
            and re.fullmatch(r"\d{8}-\d{6}-\d{6}", state["backup"]),
            "安装记录与当前游戏不匹配，请使用原来的版本和游戏库。",
        )
        backup = target(self.store, state["backup"])
        pristine = json.loads(target(backup, "manifest.json").read_bytes())
        require(dict(state, phase="prepared") == pristine, "备份清单不一致")
        require(fingerprint(target(backup, "config.ini")) == state["config"], "原版配置备份损坏")
        for name, original in state["original"].items():
            if original:
                require(
                    fingerprint(target(backup / "original", name)) == original,
                    "原件备份损坏 " + name,
                )
        return state

    def load(self):
        require(
            fingerprint(self.payload) == self.checksum, "补丁数据缺失或损坏，请重新解压完整补丁包。"
        )
        with zipfile.ZipFile(self.payload) as z:
            manifest = json.loads(z.read("manifest.json"))
            require(manifest["version"] == VERSION, "补丁版本不匹配")
            files = manifest["files"]
            require(set(z.namelist()) == set(files) | {"manifest.json"}, "补丁清单不一致")
            for name, expected in files.items():
                target(self.assets, name)
                require(digest(z.read(name)) == expected, "校验失败 " + name)
        return manifest

    def check_game(self, m):
        import steam

        steam.check_version(self.game)
        require(self.config.is_file(), "请先从 Steam 启动一次原版并退出。")
        require(m["original_fonts"] == steam.BASELINE["original_fonts"], "未识别的原始字体版本")
        require(set(m["groups"]) == set(steam.discover(self.game)), "DLC 目录有变化，已停止安装。")

    def move_cache(self, dest):
        dest.mkdir(exist_ok=False)
        if not self.cache.is_dir():
            return
        for db in sorted(self.cache.glob("Localization-*.db")):
            require(not db.is_symlink() and db.is_file(), "本地化缓存异常")
            db.rename(dest / db.name)

    def status(self, m):
        drift = [f for f, h in m["files"].items() if fingerprint(target(self.assets, f)) != h]
        lang = current_lang(self.config.read_bytes())
        print(
            f"补丁 v{m['version']}   语言 {lang.decode()}   文件校验 {len(m['files']) - len(drift)}/{len(m['files'])}"
        )
        if self.active.exists():
            print("原件备份", self.store / self.state()["backup"])
        return not drift and lang == ZH

    def install(self, m):
        self.check_game(m)
        if self.active.exists():
            state = self.state()
            if (
                state["phase"] == "installed"
                and state["package"] == self.checksum
                and self.status(m)
            ):
                print("简体中文已安装，无需重复操作。")
                return
            raise RuntimeError("已有安装记录。请先运行「还原原版」，再安装。")
        old = self.config.read_bytes()
        require(current_lang(old) == b"en_US", "请先恢复游戏文本语言为英语，避免覆盖其他汉化。")
        backup = self.store / stamp()
        backup.mkdir(mode=0o700)
        state = {
            "version": VERSION,
            "game": str(self.game),
            "package": self.checksum,
            "backup": backup.name,
            "phase": "prepared",
            "original": {},
            "installed": m["files"],
            "dirs": [],
            "config": digest(old),
        }
        for name in m["files"]:
            path = target(self.assets, name)
            orig = fingerprint(path)
            require(
                orig == m["original_fonts"].get(name), "原件有改动或已安装其他补丁，已停止 " + name
            )
            state["original"][name] = orig
            if orig:
                copy = backup / "original" / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, copy)
                require(fingerprint(copy) == orig, "备份校验失败 " + name)
            for d in path.parents:
                if d == self.assets or d.exists():
                    break
                state["dirs"].append(str(d.relative_to(self.assets)))
        state["dirs"] = sorted(set(state["dirs"]), key=lambda s: -len(Path(s).parts))
        shutil.copy2(self.config, backup / "config.ini")
        require(fingerprint(backup / "config.ini") == digest(old), "配置备份失败")
        record(backup / "manifest.json", state)
        record(self.active, state)
        try:
            with zipfile.ZipFile(self.payload) as z:
                for name, h in m["files"].items():
                    path = target(self.assets, name)
                    require(
                        fingerprint(path) == state["original"][name], "安装中检测到外部更改 " + name
                    )
                    data = z.read(name)
                    require(digest(data) == h, "资源包已改动")
                    commit(path, data)
            require(self.config.read_bytes() == old, "配置已改动，停止安装")
            commit(self.config, language(old, ZH), self.config.stat().st_mode & 0o777)
            self.move_cache(backup / "localization")
            require(self.status(m), "安装后的核对失败")
            state["phase"] = "installed"
            record(self.active, state)
        except BaseException:
            self.restore()
            raise
        print("安装完成。请在 Steam 启动游戏，在启动器中点 PLAY。")

    def restore(self):
        if not self.active.exists():
            print("当前没有待还原的补丁。")
            return
        s = self.state()
        b = target(self.store, s["backup"])
        before = (b / "config.ini").read_bytes()
        now = self.config.read_bytes() if self.config.exists() else before
        new = language(now, current_lang(before)) if current_lang(now) == ZH else now
        for name, h in s["original"].items():
            path = target(self.assets, name)
            require(
                fingerprint(path) in {None, h, s["installed"][name]},
                "文件已被其他程序改动，保留现场 " + name,
            )
        after = b / ("restore-" + stamp())
        after.mkdir()
        if s["phase"] != "prepared":
            s["phase"] = "restoring"
            record(self.active, s)
            self.move_cache(after / "localization")
        for name, h in s["original"].items():
            path = target(self.assets, name)
            current = fingerprint(path)
            if current == h:
                continue
            require(current in {None, s["installed"][name]}, "还原过程中发现外部修改 " + name)
            if h:
                original = b / "original" / name
                commit(path, original.read_bytes(), original.stat().st_mode & 0o777)
                shutil.copystat(original, path)
            elif path.exists():
                saved = after / "patch" / name
                saved.parent.mkdir(parents=True, exist_ok=True)
                # A game library may be on a different volume from Application Support.
                shutil.copy2(path, saved)
                require(
                    fingerprint(saved) == fingerprint(path) == s["installed"][name],
                    "备份补丁文件失败",
                )
                path.unlink()
            require(fingerprint(path) == h, "原件还原失败 " + name)
        for name in s["dirs"]:
            p = target(self.assets, name)
            if p.is_dir() and not any(p.iterdir()):
                p.rmdir()
        require(not self.config.exists() or self.config.read_bytes() == now, "还原时配置发生变化")
        if not self.config.exists() or new != now:
            if self.config.exists():
                shutil.copy2(self.config, after / "config.ini")
            commit(self.config, new, (b / "config.ini").stat().st_mode & 0o777)
        for db in (b / "localization").glob("Localization-*.db"):
            path = target(self.cache, db.name)
            if not path.exists():
                commit(path, db.read_bytes())
        self.active.rename(after / "restored.json")
        print("原版资源已还原。备份仍在", b)
