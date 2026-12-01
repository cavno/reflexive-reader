#!/usr/bin/env bash
# 一键安装为系统服务（Ubuntu 22.04 / 24.04）
# 用法：在解压后的项目目录中执行  sudo bash deploy/install_ubuntu.sh
#       订阅命令行模式（claude_cli / codex_cli / agy_cli）需让服务以“已登录 CLI 的普通用户”运行：
#       sudo SVC_USER=rr bash deploy/install_ubuntu.sh        （rr 换成你的用户名，见 DEPLOY_UBUNTU.md 第 5、6 步）
#       gemini_api_cli（Google 官方 gemini-api，用 API 密钥）不需要登录，也不需要 SVC_USER：
#       把 gemini-api 装到 /usr/local/bin 后按默认方式安装即可（见 DEPLOY_UBUNTU.md 第 5.5 节）
#       同时配置 Nginx：sudo WITH_NGINX=1 DOMAIN=你的域名 bash deploy/install_ubuntu.sh（没有域名省略 DOMAIN）
#       不需要服务端 PDF 排版（省约 300 MB）：sudo WITH_PDF=0 bash deploy/install_ubuntu.sh
# 升级：在新代码包目录里再执行一次即可；.env、数据目录保留，未指定 SVC_USER 时沿用现有服务的运行用户，
#       certbot 配置过 HTTPS 的 Nginx 站点不会被覆盖
# 作用：安装系统依赖 → 复制到 /opt/reflexive-reader → 创建专用用户 → 建虚拟环境装依赖
#       → 安装 systemd 服务并启动 → （可选）配置 Nginx
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "请用 sudo 运行：sudo bash deploy/install_ubuntu.sh"; exit 1; fi

SRC="$(cd "$(dirname "$0")/.." && pwd)"
DEST=/opt/reflexive-reader
UNIT=/etc/systemd/system/reflexive-reader.service
# 未指定 SVC_USER 时：升级沿用现有服务的运行用户（避免订阅 CLI 模式升级后被改回 reflexive），新装默认 reflexive
if [ -z "${SVC_USER:-}" ] && [ -f "$UNIT" ]; then
  SVC_USER=$(sed -n 's/^User=//p' "$UNIT" | head -n1)
  if [ -n "$SVC_USER" ]; then echo "==> 沿用现有服务的运行用户：$SVC_USER（要更换请指定 SVC_USER=…）"; fi
fi
SVC_USER=${SVC_USER:-reflexive}
WITH_PDF=${WITH_PDF:-1}

echo "==> [1/6] 安装系统依赖"
apt-get update -y
apt-get install -y python3 python3-venv python3-pip rsync

PYV=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || { echo "✗ 系统 Python 为 $PYV，需要 3.10+（请使用 Ubuntu 22.04 或更新版本）"; exit 1; }

echo "==> [2/6] 复制程序到 $DEST"
mkdir -p "$DEST"
# data（旧版本的记录）、.env、.local 均保留；新版本记录在 /var/lib/reflexive-reader
rsync -a --delete --exclude .venv --exclude data --exclude .env --exclude .local --exclude .playwright --exclude '__pycache__' "$SRC/" "$DEST/"
mkdir -p "$DEST/data"

echo "==> [3/6] 创建运行用户 $SVC_USER"
id -u "$SVC_USER" >/dev/null 2>&1 || useradd --system --home "$DEST" --shell /usr/sbin/nologin "$SVC_USER"
SVC_GROUP=$(id -gn "$SVC_USER")

echo "==> [4/6] 创建虚拟环境并安装依赖"
[ -x "$DEST/.venv/bin/python" ] || python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/python" -m pip install -q --upgrade pip
"$DEST/.venv/bin/python" -m pip install -q -r "$DEST/requirements.txt"
touch "$DEST/.venv/.deps-ok"

# 可选：服务端 PDF 导出（Playwright + 无头 Chromium + 中文字体）。失败不影响主程序：网页会改用浏览器打印
if [ "$WITH_PDF" = "1" ]; then
  echo "   安装 PDF 导出组件（中文字体 + Chromium，约 300 MB；不需要可用 WITH_PDF=0 跳过）"
  apt-get install -y fonts-noto-cjk || echo "   ⚠ 中文字体安装失败：稍后手动 sudo apt install -y fonts-noto-cjk"
  if "$DEST/.venv/bin/python" -m pip install -q -r "$DEST/requirements-pdf.txt" \
     && PLAYWRIGHT_BROWSERS_PATH="$DEST/.playwright" "$DEST/.venv/bin/python" -m playwright install --with-deps chromium; then
    echo "   ✓ PDF 导出组件已安装（$DEST/.playwright）"
  else
    echo "   ⚠ PDF 组件安装失败，网页导出 PDF 时会改用浏览器“打印 → 另存为 PDF”。详见 DEPLOY_UBUNTU.md“导出 HTML / PDF”"
  fi
fi

if [ ! -f "$DEST/.env" ]; then
  if [ -f "$SRC/.env" ]; then cp "$SRC/.env" "$DEST/.env"; else cp "$DEST/.env.example" "$DEST/.env"; fi
fi
# 让命令行工具（app.check / app.library）与服务使用同一个数据目录
if ! grep -qE '^DATA_DIR=.+' "$DEST/.env"; then
  printf '\n# 由安装脚本添加：剖析记录目录（与 systemd 服务一致）\nDATA_DIR=/var/lib/reflexive-reader\n' >> "$DEST/.env"
fi
mkdir -p /var/lib/reflexive-reader
chown -R "$SVC_USER:$SVC_GROUP" "$DEST" /var/lib/reflexive-reader
chmod 600 "$DEST/.env"

echo "==> [5/6] 安装并启动 systemd 服务（运行用户：$SVC_USER）"
cp "$DEST/deploy/reflexive-reader.service" "$UNIT"
sed -i "s/^User=.*/User=$SVC_USER/; s/^Group=.*/Group=$SVC_GROUP/" "$UNIT"
systemctl daemon-reload
systemctl enable --now reflexive-reader
systemctl restart reflexive-reader   # 升级时让新代码生效（新装时等同于启动）
sleep 2
systemctl --no-pager --lines=5 status reflexive-reader || true

echo "==> [6/6] Nginx（可选）"
SITE=/etc/nginx/sites-available/reflexive-reader
if [ "${WITH_NGINX:-0}" = "1" ]; then
  apt-get install -y nginx
  if [ -f "$SITE" ] && grep -q "managed by Certbot" "$SITE"; then
    # certbot 已在该站点写入 HTTPS 配置：覆盖会丢掉证书设置，保留原样
    echo "   检测到 certbot 已为该站点配置 HTTPS，保留现有 Nginx 配置（未改动）"
  else
    cp "$DEST/deploy/nginx-reflexive-reader.conf" "$SITE"
    sed -i "s/server_name example.com;/server_name ${DOMAIN:-_};/" "$SITE"
  fi
  ln -sf "$SITE" /etc/nginx/sites-enabled/reflexive-reader
  rm -f /etc/nginx/sites-enabled/default
  nginx -t && systemctl reload nginx
  echo "   Nginx 已配置，访问 http://${DOMAIN:-<服务器IP>}/"
else
  echo "   跳过。如需 Nginx：sudo WITH_NGINX=1 DOMAIN=你的域名 bash deploy/install_ubuntu.sh（没有域名省略 DOMAIN）"
fi

# 订阅 CLI 常见误区：用 root 安装/登录了 CLI，服务却以普通用户运行（进不了 /root，也读不到登录信息）
for CLI_PATH in $( (grep -E '^(CLAUDE|CODEX|AGY|GEMINI)_CLI_PATH=["'"'"']?/' "$DEST/.env" || true) | cut -d= -f2- | tr -d "\"'"); do
  if ! sudo -u "$SVC_USER" test -x "$CLI_PATH"; then
    echo "   ⚠ 服务用户 $SVC_USER 无法执行 $CLI_PATH（常见原因：CLI 装在 /root 等其他用户的家目录）。"
    echo "     请以普通用户安装并登录 CLI，再用 sudo SVC_USER=该用户 bash deploy/install_ubuntu.sh 重装，"
    echo "     详见 DEPLOY_UBUNTU.md 第 5 步（含“已经用 root 装了 CLI 怎么办”）"
  fi
done
# gemini-api 用 API 密钥、不需要登录：只要服务用户能执行即可（建议装在 /usr/local/bin）
GAPI_PATH=$( (grep -E '^GEMINI_API_CLI_PATH=["'"'"']?/' "$DEST/.env" || true) | tail -n1 | cut -d= -f2- | tr -d "\"'")
if [ -n "$GAPI_PATH" ] && ! sudo -u "$SVC_USER" test -x "$GAPI_PATH"; then
  echo "   ⚠ 服务用户 $SVC_USER 无法执行 $GAPI_PATH。gemini-api 不需要登录，把它装到 /usr/local/bin 即可"
  echo "     （DEPLOY_UBUNTU.md 第 5.5 节），再把 .env 里的 GEMINI_API_CLI_PATH 改成新路径并重启服务"
fi

cat <<EOF

✓ 安装完成（服务运行用户：$SVC_USER；对应 DEPLOY_UBUNTU.md 第 6 步）
  接下来按文档第 7 ~ 11 步：
  第 7 步 编辑配置：          sudo nano $DEST/.env
       API 密钥模式：设置 LLM_PROVIDER=gemini / openai / anthropic / openrouter，填对应的 API Key
       付费订阅模式：LLM_PROVIDER=claude_cli / codex_cli / agy_cli，服务须以已登录 CLI 的普通用户运行
                   （SVC_USER=该用户），并把 CODEX_CLI_PATH 等设为 which 输出的绝对路径（文档第 5 步）
       Gemini API CLI：LLM_PROVIDER=gemini_api_cli，填 GEMINI_API_KEY（按用量计费，不是订阅额度；不需要登录、
                   不需要 SVC_USER），GEMINI_API_CLI_PATH=/usr/local/bin/gemini-api（文档第 5.5 节）
       改完重启：              sudo systemctl restart reflexive-reader
  第 8 步 自检：              cd $DEST && sudo -u $SVC_USER .venv/bin/python -m app.check
       PDF 导出：WITH_PDF=$WITH_PDF（服务端排版状态见自检输出末尾的 [PDF 导出] 行）
  第 9 步 设置管理员（只有管理员能上传、选模型、发起剖析；访客免登录、只能浏览已公开的记录并导出）：
                             cd $DEST && sudo -u $SVC_USER .venv/bin/python -m app.users add admin
       或在 .env 中设置 APP_PASSWORD=（可写 python -m app.users hash 生成的 scrypt 哈希）
       · 一个管理员都没设置时，只有本机访问（如 SSH 隧道）才有管理权限，其他人都是访客
       · PUBLIC_ACCESS=0 整站私有；PUBLIC_SOURCE_TEXT=0（默认）原文不对访客公开；
         DEFAULT_VISIBILITY=private 可让未设置过的旧记录先对访客隐藏（详见 DEPLOY_UBUNTU.md“访问权限”）
  第 10 步 防火墙与云安全组放行 80/443（先 sudo ufw allow OpenSSH 再启用 ufw），浏览器打开网址
  第 11 步 有域名时配置 HTTPS：sudo apt install -y certbot python3-certbot-nginx && sudo certbot --nginx -d 你的域名
  查看日志：                 sudo journalctl -u reflexive-reader -f
  之后常改的参数（默认模型、候选模型、反身轮数、访客权限等）：管理员登录后在网页“⚙ 设置”中修改，
  立即生效、无需重启；密钥、接口地址、CLI 路径仍在 .env 中修改并重启

  剖析记录（资料库）保存在：/var/lib/reflexive-reader   （与程序目录分离，升级不会丢失）
  · 含 jobs/（报告）、sources/（原文库）、users.json、secret.key、settings.json；升级只需换代码包
  · 升级：在新代码包目录里再执行一次本脚本（自动沿用运行用户 $SVC_USER 与已有的 HTTPS 配置）
  · 换服务器：网页“资料库 → 备份全部（ZIP）”，或停服务后打包整个 /var/lib/reflexive-reader
  · 旧版本 $DEST/data/jobs 中的记录会在首次启动时自动复制过来
  · 从别处导入记录（JSON / 备份 ZIP / 新版 Markdown / 旧版 data/jobs 目录）：
      cd $DEST && sudo -u $SVC_USER .venv/bin/python -m app.library import /路径/到/备份
    或在网页“资料库 → 导入…”中上传
  · 备份全部：网页“资料库 → 备份全部（ZIP）”，或
      cd $DEST && sudo -u $SVC_USER .venv/bin/python -m app.library export /tmp/rr-backup.zip
EOF
