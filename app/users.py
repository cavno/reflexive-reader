"""管理员账号命令行（不开放注册：账号只能在服务器上用这个命令或 .env 设置）。

用法（路线 A 在程序目录执行；路线 B 先 cd /opt/reflexive-reader，并在命令前加 sudo -u reflexive）：
    .venv/bin/python -m app.users list                 列出管理员（.env 中的 APP_USER 与 users.json 中的账号）
    .venv/bin/python -m app.users add 名字             新增管理员（交互输入两次密码）
    .venv/bin/python -m app.users passwd 名字          修改密码（该账号已登录的浏览器随之失效）
    .venv/bin/python -m app.users del 名字             删除管理员（该账号已登录的浏览器随之失效）
    .venv/bin/python -m app.users hash                 生成 scrypt 哈希，可填进 .env 的 APP_PASSWORD（不再存明文）
    .venv/bin/python -m app.users logout-all           让所有已登录的浏览器退出登录（更换签名密钥）
  add / passwd / hash 也可从标准输入读取密码：echo '新密码' | .venv/bin/python -m app.users add 名字 --stdin

账号保存在 <DATA_DIR>/users.json（只存 scrypt 哈希，权限 600）；与 .env 的 APP_USER 同名时以 users.json 为准。
改动立即生效，无需重启服务。
"""
from __future__ import annotations

import getpass
import sys

from . import auth
from .config import settings


def _read_password(use_stdin: bool, confirm: bool = True) -> str:
    if use_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    pw = getpass.getpass("密码：")
    if confirm and getpass.getpass("再输入一次：") != pw:
        raise ValueError("两次输入的密码不一致")
    return pw


def _cli(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    use_stdin = "--stdin" in argv
    args = [a for a in argv if not a.startswith("--")]
    cmd, rest = args[0], args[1:]
    try:
        if cmd == "list":
            file_users = auth.users.all()
            env_name = (settings.app_user or "admin").strip() or "admin"
            print(f"数据目录：{settings.data_dir}")
            if not file_users and not settings.app_password:
                print("尚未配置管理员：目前只有本机访问（127.0.0.1 / SSH 隧道）拥有管理权限。")
            for name, u in sorted(file_users.items()):
                print(f"  {name}\t（users.json）")
            if settings.app_password:
                shadow = "，已被 users.json 中的同名账号覆盖" if env_name in file_users else ""
                kind = "scrypt 哈希" if auth.is_hash(settings.app_password) else "明文，建议改用 hash 命令生成的哈希"
                print(f"  {env_name}\t（.env 的 APP_USER / APP_PASSWORD，{kind}{shadow}）")
            return 0
        if cmd in ("add", "passwd"):
            if len(rest) != 1:
                print(f"用法：python -m app.users {cmd} 名字")
                return 2
            name = rest[0]
            exists = auth.users.get(name) is not None
            if cmd == "add" and exists:
                print(f"✗ {name} 已存在；修改密码请用：python -m app.users passwd {name}")
                return 1
            if cmd == "passwd" and not exists and not (settings.app_password and name == settings.app_user):
                print(f"✗ 没有管理员 {name}；新增请用：python -m app.users add {name}")
                return 1
            auth.users.set_password(name, _read_password(use_stdin))
            note = ""
            if settings.app_password and name == ((settings.app_user or "admin").strip() or "admin"):
                note = "（与 .env 的 APP_USER 同名：今后以这里设置的密码为准，.env 中的 APP_PASSWORD 对该账号不再生效）"
            print(f"✓ 已{'新增' if cmd == 'add' else '修改'}管理员 {name}{note}。保存在 {auth.users.path}")
            if cmd == "passwd":
                print("  该账号此前登录的浏览器已全部失效，需要重新登录。")
            return 0
        if cmd in ("del", "delete", "rm"):
            if len(rest) != 1:
                print("用法：python -m app.users del 名字")
                return 2
            if auth.users.delete(rest[0]):
                print(f"✓ 已删除 {rest[0]}（该账号已登录的浏览器随之失效）")
                if settings.app_password and rest[0] == settings.app_user:
                    print("  注意：.env 中仍设置了同名的 APP_USER / APP_PASSWORD，该账号仍可用 .env 中的密码登录。")
                return 0
            print(f"✗ users.json 中没有 {rest[0]}" + ("（.env 中的账号请直接编辑 .env）" if rest[0] == settings.app_user else ""))
            return 1
        if cmd == "hash":
            pw = _read_password(use_stdin)
            if len(pw) < auth.MIN_PASSWORD:
                raise ValueError(f"密码至少 {auth.MIN_PASSWORD} 位")
            print(auth.hash_password(pw))
            print("↑ 把这一整行填到 .env 的 APP_PASSWORD= 后面（不加引号），然后重启服务。", file=sys.stderr)
            return 0
        if cmd == "logout-all":
            if auth.rotate_secret():
                print(f"✓ 已更换签名密钥（{auth.secret_path()}），所有浏览器需要重新登录。无需重启服务。")
                return 0
            print("✗ .env 中设置了 SECRET_KEY：请把它改成新的随机值并重启服务，即可让所有登录失效。")
            return 1
    except ValueError as exc:
        print(f"✗ {exc}")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\n已取消")
        return 1
    print(f"未知命令：{cmd}\n{__doc__}")
    return 2


if __name__ == "__main__":
    raise SystemExit(_cli(sys.argv[1:]))
