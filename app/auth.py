"""访问权限：访客 / 管理员两种角色。不做开放注册，不用数据库。

- 访客：无需登录，只能浏览“已完成且访客可见”的记录，可导出 Markdown / JSON / HTML / PDF（导出从不调用模型）。
  PUBLIC_ACCESS=0 时整站私有，访客只能看到登录页。
- 管理员：上传、选择模型、开始剖析、重新剖析、模型检测、整理 / 删除 / 导入 / 备份、设置记录可见性。
  账号来源（可同时存在，同名时以 users.json 为准）：
    1) .env 的 APP_USER / APP_PASSWORD（密码可写明文，也可写 `python -m app.users hash` 生成的 scrypt 哈希）；
    2) `python -m app.users add 名字` 添加的账号，scrypt 哈希保存在 <DATA_DIR>/users.json。
  一个管理员都没配置时，只有本机访问（127.0.0.1 直连或 SSH 隧道）拥有管理权限，其他人都是访客。
- 登录状态：HMAC-SHA256 签名的 Cookie（HttpOnly、SameSite=Lax），内含“密码版本”——
  改密码（或改 .env 中的 APP_PASSWORD）后，旧的登录 Cookie 立即失效；`python -m app.users logout-all` 让所有登录失效。
- 防护：同一 IP 登录失败过多时暂停登录；所有写操作（POST/PUT/PATCH/DELETE）检查 Origin / Referer /
  Sec-Fetch-Site，拒绝跨站提交；访客的服务端 PDF 排版按 IP 限流。
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlsplit

from .config import settings

COOKIE = "rr_session"
# scrypt 参数：N=2^15、r=8、p=1 ≈ 32 MB 内存、约 0.1 秒 / 次；参数写进哈希串，以后调整也能验证旧哈希
SCRYPT_N, SCRYPT_R, SCRYPT_P, SCRYPT_LEN = 2 ** 15, 8, 1, 32
_MAXMEM = 256 * 1024 * 1024
MIN_PASSWORD = 8
NAME_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,64}$")


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode("ascii").rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


# ---------------------------------------------------------------- 密码哈希（scrypt）
def hash_password(password: str, *, n: int = SCRYPT_N, r: int = SCRYPT_R, p: int = SCRYPT_P) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=SCRYPT_LEN, maxmem=_MAXMEM)
    return f"scrypt${n}${r}${p}${_b64(salt)}${_b64(dk)}"


def is_hash(s: str) -> bool:
    return isinstance(s, str) and s.startswith("scrypt$") and s.count("$") == 5


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, dk = stored.split("$")
        want = _unb64(dk)
        got = hashlib.scrypt(password.encode("utf-8"), salt=_unb64(salt), n=int(n), r=int(r), p=int(p),
                             dklen=len(want), maxmem=_MAXMEM)
        return hmac.compare_digest(got, want)
    except (ValueError, TypeError):
        return False


_DUMMY_HASH: str | None = None


def _dummy_hash() -> str:
    """用户名不存在时也做一次同样耗时的 scrypt，避免通过响应时间猜出有效用户名。"""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_urlsafe(12))
    return _DUMMY_HASH


# ---------------------------------------------------------------- 签名密钥
_secret_lock = threading.Lock()
_secret_cache: tuple[str, bytes] | None = None


def secret_path() -> Path:
    return settings.data_dir / "secret.key"


def secret() -> bytes:
    global _secret_cache
    if settings.secret_key:
        return settings.secret_key.encode("utf-8")
    path = secret_path()
    with _secret_lock:
        if _secret_cache and _secret_cache[0] == str(path) and path.exists():
            return _secret_cache[1]
        try:
            key = path.read_text(encoding="ascii").strip()
        except OSError:
            key = ""
        if len(key) < 32:
            key = secrets.token_urlsafe(48)
            _write_private(path, key + "\n")
        _secret_cache = (str(path), key.encode("ascii"))
        return _secret_cache[1]


def rotate_secret() -> bool:
    """更换签名密钥 → 所有已登录的 Cookie 立即失效。设置了 SECRET_KEY 时无法自动更换，返回 False。"""
    global _secret_cache
    if settings.secret_key:
        return False
    with _secret_lock:
        _write_private(secret_path(), secrets.token_urlsafe(48) + "\n")
        _secret_cache = None
    return True


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


# ---------------------------------------------------------------- 管理员账号
class UserStore:
    """<DATA_DIR>/users.json：{"version": 1, "users": {名字: {"hash": "scrypt$…", "created_at", "updated_at"}}}。
    按文件修改时间自动重新读取：命令行改了密码，正在运行的服务马上生效（旧登录随之失效）。"""

    def __init__(self, path: Path | None = None) -> None:
        self._path = Path(path) if path else None
        self._lock = threading.RLock()
        self._stamp: tuple | None = None
        self._users: dict[str, dict] = {}

    @property
    def path(self) -> Path:
        return self._path or settings.data_dir / "users.json"

    def _load(self) -> dict[str, dict]:
        with self._lock:
            try:
                st = self.path.stat()
                stamp = (str(self.path), st.st_mtime_ns, st.st_size)
            except OSError:
                self._stamp, self._users = None, {}
                return self._users
            if stamp != self._stamp:
                try:
                    raw = json.loads(self.path.read_text(encoding="utf-8"))
                    users = raw.get("users") if isinstance(raw, dict) else None
                    self._users = {k: v for k, v in (users or {}).items()
                                   if isinstance(v, dict) and is_hash(v.get("hash", ""))}
                except (OSError, ValueError):
                    self._users = {}
                self._stamp = stamp
            return self._users

    def all(self) -> dict[str, dict]:
        return dict(self._load())

    def get(self, name: str) -> dict | None:
        return self._load().get(name)

    def _save(self, users: dict[str, dict]) -> None:
        _write_private(self.path, json.dumps({"version": 1, "users": users}, ensure_ascii=False, indent=1) + "\n")
        self._stamp = None

    def set_password(self, name: str, password: str) -> bool:
        """新增或修改密码；返回是否为新账号。"""
        if not NAME_RE.match(name or ""):
            raise ValueError("用户名只能包含字母、数字和 _ . @ -，长度 1-64")
        if len(password or "") < MIN_PASSWORD:
            raise ValueError(f"密码至少 {MIN_PASSWORD} 位")
        with self._lock:
            users = self.all()
            now = round(time.time(), 3)
            new = name not in users
            users[name] = {"hash": hash_password(password), "created_at": users.get(name, {}).get("created_at", now),
                           "updated_at": now}
            self._save(users)
            return new

    def delete(self, name: str) -> bool:
        with self._lock:
            users = self.all()
            if name not in users:
                return False
            users.pop(name)
            self._save(users)
            return True


users = UserStore()

_env_cache: tuple[str, str] | None = None  # (APP_PASSWORD 原值, 内存中的 scrypt 哈希)


def _env_account() -> tuple[str, str, str] | None:
    """(用户名, scrypt 哈希, 密码版本)；未设置 APP_PASSWORD 时为 None。
    明文密码只在启动后第一次用到时哈希一次，内存里不保留可直接比对的明文。"""
    global _env_cache
    pw = settings.app_password or ""
    if not pw:
        return None
    name = (settings.app_user or "admin").strip() or "admin"
    if is_hash(pw):
        h = pw
    else:
        if not _env_cache or not hmac.compare_digest(_env_cache[0], pw):
            _env_cache = (pw, hash_password(pw))
        h = _env_cache[1]
    ver = hmac.new(secret(), b"env:" + pw.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    return name, h, ver


def account(name: str) -> dict | None:
    """{"name", "hash", "ver", "source"}；同名时 users.json 优先（便于用命令行改掉 .env 里的弱密码）。"""
    u = users.get(name)
    if u:
        ver = hmac.new(secret(), b"file:" + u["hash"].encode("ascii"), hashlib.sha256).hexdigest()[:16]
        return {"name": name, "hash": u["hash"], "ver": ver, "source": "users.json"}
    env = _env_account()
    if env and hmac.compare_digest(env[0], name or ""):
        return {"name": env[0], "hash": env[1], "ver": env[2], "source": ".env"}
    return None


def admin_names() -> list[str]:
    names = list(users.all())
    if settings.app_password:
        n = (settings.app_user or "admin").strip() or "admin"
        if n not in names:
            names.append(n)
    return names


def admins_configured() -> bool:
    return bool(settings.app_password) or bool(users.all())


def check_login(name: str, password: str) -> dict | None:
    acc = account((name or "").strip())
    if not acc:
        verify_password(password or "", _dummy_hash())
        return None
    return acc if verify_password(password or "", acc["hash"]) else None


# ---------------------------------------------------------------- 签名 Cookie
def make_token(acc: dict, now: float | None = None) -> str:
    now = time.time() if now is None else now
    payload = {"u": acc["name"], "v": acc["ver"], "iat": int(now), "exp": int(now + settings.session_days * 86400)}
    body = _b64(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    sig = _b64(hmac.new(secret(), body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def read_token(token: str | None, now: float | None = None) -> str | None:
    """验证签名、有效期与密码版本；有效时返回用户名。"""
    if not token or token.count(".") != 1:
        return None
    body, sig = token.split(".")
    want = _b64(hmac.new(secret(), body.encode("ascii", "replace"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, want):
        return None
    try:
        payload = json.loads(_unb64(body))
    except (ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or int(payload.get("exp") or 0) < (time.time() if now is None else now):
        return None
    acc = account(str(payload.get("u") or ""))
    if not acc or not hmac.compare_digest(str(payload.get("v") or ""), acc["ver"]):
        return None  # 账号已删除，或密码已修改
    return acc["name"]


def cookie_secure(request) -> bool:
    mode = settings.cookie_secure
    if mode in ("1", "true", "yes", "on"):
        return True
    if mode in ("0", "false", "no", "off"):
        return False
    if request.url.scheme == "https":
        return True
    return _from_proxy(request) and request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


# ---------------------------------------------------------------- 来源 IP
def _ip(s: str):
    try:
        return ipaddress.ip_address((s or "").strip().strip("[]"))
    except ValueError:
        return None


def _loopback(s: str) -> bool:
    ip = _ip(s)
    return bool(ip and (ip.is_loopback or (getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_loopback)))


def peer_ip(request) -> str:
    return request.client.host if request.client else ""


def _from_proxy(request) -> bool:
    peer = _ip(peer_ip(request))
    if not peer:
        return False
    for item in settings.trusted_proxies:
        try:
            if peer in ipaddress.ip_network(item.strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def client_ip(request) -> str:
    """访客的真实 IP：只有直接来源是受信任的反向代理时，才采信 X-Real-IP / X-Forwarded-For（取最右一项）。"""
    if _from_proxy(request):
        xr = request.headers.get("x-real-ip", "").strip()
        if xr:
            return xr
        xff = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",") if x.strip()]
        if xff:
            return xff[-1]
    return peer_ip(request)


def is_local(request) -> bool:
    """本机访问：直接来源是回环地址；经反向代理转发时，以代理报告的真实来源为准。"""
    if not _loopback(peer_ip(request)):
        return False
    h = request.headers
    if h.get("x-real-ip") or h.get("x-forwarded-for"):
        return _loopback(client_ip(request))
    return not h.get("forwarded")  # 只带标准 Forwarded 头的代理：无法确认来源，按非本机处理


# ---------------------------------------------------------------- 角色
def resolve_without_cookie(request) -> dict:
    if not admins_configured() and is_local(request):
        return {"role": "admin", "user": "", "via": "local"}
    return {"role": "guest", "user": "", "via": ""}


def resolve(request) -> dict:
    name = read_token(request.cookies.get(COOKIE))
    if name:
        return {"role": "admin", "user": name, "via": "session"}
    return resolve_without_cookie(request)


def is_admin(request) -> bool:
    ctx = getattr(request.state, "auth", None) or resolve(request)
    return ctx["role"] == "admin"


def can_view_source(request) -> bool:
    return is_admin(request) or settings.public_source_text


# ---------------------------------------------------------------- 跨站提交
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def same_origin(request) -> bool:
    """写操作必须来自本站页面。浏览器跨站提交时总会带 Origin（或 Referer / Sec-Fetch-Site），据此拒绝；
    完全不带这些头的请求来自命令行工具（curl 等），它们不会自动携带浏览器的 Cookie，不构成跨站伪造。
    只比较主机名不比较端口：Nginx 的 Host $host 不含端口，而 Cookie 本身也不区分端口。"""
    h = request.headers
    sfs = h.get("sec-fetch-site", "").lower()
    if sfs and sfs not in ("same-origin", "none"):
        return False
    src = h.get("origin") or h.get("referer") or ""
    if not src:
        return True
    if src == "null":
        return False
    want = (h.get("host") or "").lower()
    got = (urlsplit(src).hostname or "").lower()
    want_host = urlsplit(f"//{want}").hostname or want
    return bool(got) and got == want_host


# ---------------------------------------------------------------- 限流
class RateLimiter:
    """滑动窗口计数（进程内存；服务只能单进程运行，见 run.sh）。"""

    def __init__(self) -> None:
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def _q(self, key: str, window: float, now: float) -> deque:
        q = self._hits.setdefault(key, deque())
        while q and q[0] <= now - window:
            q.popleft()
        if len(self._hits) > 20000:  # 防止大量不同 IP 撑大内存
            for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - window]:
                self._hits.pop(k, None)
        return q

    def count(self, key: str, window: float) -> int:
        with self._lock:
            return len(self._q(key, window, time.time()))

    def retry_after(self, key: str, window: float) -> int:
        with self._lock:
            q = self._q(key, window, time.time())
            return max(1, int(q[0] + window - time.time()) + 1) if q else 0

    def add(self, key: str) -> None:
        with self._lock:
            self._hits.setdefault(key, deque()).append(time.time())

    def hit(self, key: str, limit: int, window: float) -> tuple[bool, int]:
        """计一次；超过上限时不计数并返回 (False, 需等待秒数)。"""
        with self._lock:
            now = time.time()
            q = self._q(key, window, now)
            if len(q) >= limit:
                return False, max(1, int(q[0] + window - now) + 1)
            q.append(now)
            return True, 0

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


login_failures = RateLimiter()
guest_pdf = RateLimiter()


def login_blocked(ip: str) -> int:
    """被暂停登录时返回需等待的秒数，否则 0。"""
    window = settings.login_lock_minutes * 60
    if login_failures.count(ip, window) >= settings.login_max_failures:
        return login_failures.retry_after(ip, window)
    return 0


# ---------------------------------------------------------------- 访客可访问的接口（其余一律需要管理员）
_ALWAYS = [("GET", re.compile(r"^/(?:static/.*|favicon\.ico)?$")),
           ("GET", re.compile(r"^/api/session$")),
           ("POST", re.compile(r"^/api/(?:login|logout)$"))]
_PUBLIC = [("GET", re.compile(r"^/api/(?:config|framework|jobs|export/pdf/status)$")),
           ("GET", re.compile(r"^/api/jobs/[^/]+(?:/(?:markdown|json|docx|datablock|text|rewrite/(?:markdown|json|docx)))?$")),
           ("POST", re.compile(r"^/api/jobs/[^/]+/(?:docx|rewrite/docx)$")),
           ("GET", re.compile(r"^/api/compare/(?:markdown|json|docx|rewrite(?:/(?:markdown|json|docx))?)$")),
           ("POST", re.compile(r"^/api/compare/(?:docx|rewrite/docx)$")),
           ("POST", re.compile(r"^/api/export/pdf$"))]


def guest_allowed(method: str, path: str) -> bool:
    method = "GET" if method == "HEAD" else method
    rules = _ALWAYS + (_PUBLIC if settings.public_access else [])
    return any(m == method and rx.match(path) for m, rx in rules)


# ---------------------------------------------------------------- 记录可见性
VISIBILITIES = ("public", "private")


def visibility_of(item: dict) -> str:
    """记录（完整记录或摘要）的实际可见性：内置示例总是公开；未单独设置时用 DEFAULT_VISIBILITY。"""
    if item.get("example"):
        return "public"
    v = item.get("visibility")
    return v if v in VISIBILITIES else settings.default_visibility


def guest_can_see(item: dict) -> bool:
    return item.get("status") == "done" and visibility_of(item) == "public"
