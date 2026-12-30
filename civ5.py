"""Interactive macOS launcher. Verification and recovery only use the standard library."""

import argparse
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import manage
import steam
from manage import STORE, USER, VERSION, Manager, require, target


def confirm(question):
    if input(question + " [y/N] ").strip().lower() not in {"y", "yes"}:
        raise SystemExit("已取消，未修改游戏。")


def dependencies(folder):
    require((3, 11) <= sys.version_info[:2] <= (3, 14), "生成资源需要 Python 3.11 至 3.14。")
    print("准备 Python 依赖，下载后校验 SHA-256…", flush=True)
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "pip",
            "--isolated",
            "--disable-pip-version-check",
            "install",
            "--only-binary=:all:",
            "--no-deps",
            "--require-hashes",
            "--no-compile",
            "--target",
            str(folder),
            "--index-url",
            "https://pypi.org/simple",
            "-q",
            "-r",
            str(HERE / "requirements.txt"),
        ],
        check=True,
    )
    sys.path.insert(1, str(folder))


def summary(mgr):
    if not mgr.active.exists():
        print("此工具尚未安装补丁。")
        return False
    state = mgr.state()
    print("安装记录", state["phase"])
    return (
        mgr.status({"version": state["version"], "files": state["installed"]})
        and state["phase"] == "installed"
    )


def inputs(mgr):
    require(mgr.config.is_file(), "请先从 Steam 启动游戏，进入主菜单后正常退出。")
    groups = steam.discover(mgr.game)
    fonts = mgr.assets
    if mgr.active.exists():
        state = mgr.state()
        require(state["phase"] == "installed", "检测到未完成的操作，请先还原原版。")
        fonts = target(mgr.store, state["backup"]) / "original"
    else:
        require(
            manage.current_lang(mgr.config.read_bytes()) == b"en_US", "请先将游戏文本语言设为英语。"
        )
        for rel in groups:
            require(
                not target(mgr.assets, Path(rel) / steam.LANG).exists(),
                "已存在其他中文资源，请先还原原版。",
            )
        require(
            not target(mgr.assets, steam.BASE + "/Chinese.xml").exists(), "已存在中文语言定义。"
        )
    steam.check_fonts(fonts)
    roots = steam.content_roots(mgr.game)
    _, missing = steam.sources(groups, roots)
    print("Steam Mac", steam.BASELINE["target"], "· build", steam.BASELINE["steam_build"])
    print(
        "检测到",
        len(groups),
        "组文本 ·",
        "、".join(sorted({"本体" if rel == steam.BASE else Path(rel).parts[1] for rel in groups})),
    )
    print("缺少或不匹配的资源编号", ", ".join(map(str, missing)) or "无")
    return groups, fonts, roots, missing


def produce(mgr, dest, install):
    groups, fonts, roots, missing = inputs(mgr)
    if install:
        manage.verify_stopped()
        require(not mgr.active.exists(), "请先还原旧补丁。")
        require(
            os.access(mgr.assets, os.W_OK) and os.access(mgr.config.parent, os.W_OK),
            "游戏库或配置不可写。请检查权限，不要用 sudo 运行。",
        )
        if missing:
            require(
                shutil.disk_usage(steam.STEAM).free > 5 * 1024**3,
                "Steam 所在磁盘剩余空间不足，建议至少留出 5 GiB。",
            )
            print("将通过已登录的 Steam 客户端下载所需资源，完整组合约 3.1 GiB。")
        print("将从 PyPI 准备依赖，生成资源并备份原件，随后修改游戏资源、文本语言和本地化缓存。")
        print("备份位置", mgr.store)
        confirm("确认继续安装？")
    else:
        require(not missing, "试生成不会请求 Steam 下载，请先准备所需资源。")
    dependencies(dest / "packages")
    import build

    sources = steam.acquire(groups, roots, missing)
    payload = build.build(dest / "generated", groups, sources, fonts)
    mgr.payload = payload
    mgr.checksum = manage.fingerprint(payload)
    manifest = mgr.load()
    if install:
        manage.verify_stopped()
        mgr.install(manifest)
    else:
        print("试生成通过，未写入游戏。临时资源将自动清除。")
    return manifest


def run(action):
    game = steam.find_game()
    mgr = Manager(game, USER, STORE, None, None)
    if action == "check":
        inputs(mgr)
        print("检查完成，未下载或修改任何文件。")
        return
    if action == "status":
        require(summary(mgr), "未安装、上次操作未完成或安装内容发生变化。")
        return
    if action == "test-build":
        with tempfile.TemporaryDirectory(prefix="civ5-test-") as td:
            produce(mgr, Path(td), False)
        return
    manage.verify_stopped()
    STORE.mkdir(mode=0o700, exist_ok=True)
    with target(STORE, "manager.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("已有安装或还原任务正在运行。") from None
        if action == "restore":
            if mgr.active.exists():
                mgr.state()
                confirm("还原游戏资源并恢复原文本语言？将保留备份。")
                manage.verify_stopped()
            mgr.restore()
        elif action == "install":
            if mgr.active.exists():
                require(summary(mgr), "已有未完成或已变化的补丁，请先核对备份并还原。")
                print("已安装，未重复写入。若要重新生成，请先还原。")
                return
            with tempfile.TemporaryDirectory(prefix="civ5-install-") as td:
                produce(mgr, Path(td), True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Steam 文明 V · Mac 简体中文")
    parser.add_argument(
        "action", nargs="?", choices=["check", "install", "status", "restore", "test-build"]
    )
    action = parser.parse_args().action
    print(f"《文明 V》Mac 简体中文工具 v{VERSION}")
    if action is None:
        print("1  检查环境    2  安装简体中文    3  校验已安装文件    4  还原原版    0  退出")
        choice = input("请输入数字并回车 > ").strip()
        if choice in ("0", ""):
            return
        action = {"1": "check", "2": "install", "3": "status", "4": "restore"}.get(choice)
        require(action, "请输入 0 到 4。")
    run(action)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("已中止。如有安装记录，请先检查状态。")
    except (
        OSError,
        RuntimeError,
        ValueError,
        KeyError,
        ImportError,
        subprocess.SubprocessError,
    ) as e:
        sys.exit(f"操作未完成。{e}")
