# 五阶反身阅读器 · Ubuntu VPS 部署教程（保姆级 · 从全新系统开始）

> 本教程假设你手上是一台**刚开通、什么都没做过的 Ubuntu 24.04 LTS 云服务器（VPS）**：还没执行过 `apt update`，用 root 登录。
> 照着**从上到下、一步不跳**地做，约 30 分钟就能得到一个：
>
> - **任何人打开网址就能浏览**你剖析好的报告、导出 Markdown / JSON / HTML / PDF（不耗你的 token）；
> - **只有你（管理员）登录后**才能上传文件、选择模型、发起五阶剖析；
> - 开机自启、记录与程序分离（升级只换代码包）、可选 HTTPS 的长期服务。
>
> Ubuntu 22.04 同样适用。只想在自己电脑上先试试？看[附录 A](#附录-a在自己电脑上快速试用)。
> 从旧版本升级？直接看维护篇的“[升级到新版本](#升级到新版本)”。

本程序是**完全独立**的 Python Web 应用，不依赖 Antigravity。模型可以二选一：

- **API 密钥（按量付费）**：Google Gemini、OpenAI、Anthropic Claude、OpenRouter（一个密钥用多家），或任何 OpenAI 兼容服务（DeepSeek、通义千问、Kimi、Ollama……）；
  Gemini 也可以改由 Google 官方的 **Gemini API CLI**（`gemini-api`）来调用——同一个密钥、同样按量付费；
- **付费订阅（免 API Key）**：Claude Pro/Max、ChatGPT Plus/Pro、Google AI Pro/Ultra，通过官方命令行工具（CLI）调用，**仅限本人使用**。

---

## 阅读约定（先花 1 分钟看懂）

| 标记 | 含义 | 终端提示符长这样 |
|---|---|---|
| 💻 **自己电脑** | 在你自己的 Windows（PowerShell）/ Mac（终端）上执行 | `PS C:\Users\你>` 或 `你@MacBook ~ %` |
| 🔑 **root** | 在服务器上以 root 身份执行 | `root@主机名:~#` |
| 👤 **rr** | 在服务器上以普通用户 `rr` 身份执行（第 3 步创建）；需要管理员权限的命令前面带 `sudo` | `rr@主机名:~$` |

- 文中的 `1.2.3.4` 换成你的服务器 IP，`example.com` 换成你的域名，`rr` 是本教程给普通用户起的名字（想用别的名字，就把文中所有 `rr` 一起换掉）。
- 代码框里**一行一条命令**，建议逐行复制、回车，看到没有报错再执行下一行。`#` 后面是说明，可以一起复制，不会被执行。
- 输入密码时屏幕**不显示任何字符**，这是正常的，输完回车即可。

## 部署路线图

```mermaid
flowchart TD
  S0["第 0 步 💻 先做 3 个决定"] --> S1["第 1 步 💻 准备 API 密钥 / 确认订阅"]
  S1 --> S2["第 2 步 🔑 登录 VPS，更新系统"]
  S2 --> S3["第 3 步 🔑 创建普通用户 rr"]
  S3 --> S4["第 4 步 💻→👤 上传并解压代码包"]
  S4 --> Q{"用订阅 CLI 或 gemini-api？"}
  Q -- "是" --> S5["第 5 步 👤 安装 CLI（订阅 CLI 还要登录）"]
  Q -- "否（API 密钥）" --> S6
  S5 --> S6["第 6 步 👤 一键安装"]
  S6 --> S7["第 7 步 👤 编辑 .env，重启"]
  S7 --> S8["第 8 步 👤 自检"]
  S8 --> S9["第 9 步 👤 设置管理员"]
  S9 --> S10["第 10 步 防火墙 + 安全组，打开网站"]
  S10 --> S11["第 11 步 HTTPS（有域名时）"]
```

| 篇 | 内容 |
|---|---|
| **准备篇** | 第 0 步 先做 3 个决定 · 第 1 步 申请 API 密钥 / 确认订阅（1.8：Google 三条路线与地区限制） |
| **部署篇** | 第 2 ~ 11 步（上图），最后有“部署完成检查清单” |
| **使用篇** | 访问权限 · 网页设置 · 切换模型 · 资料库 · 模型状态 · 多模型对比 · 严格分阶 · 导出 HTML / PDF |
| **维护篇** | 数据存放与备份 · 升级到新版本 · 换服务器 · 日常运维速查 · 常见问题 |
| **附录** | A 本机快速试用 · B 手动逐步安装 · C 订阅 CLI（及 gemini-api）的工作方式 · D 离线体验与测试 · E 目录结构 |

---

# 准备篇

## 第 0 步：先做 3 个决定

**决定 ①：用哪种方式调用模型？**

| | API 密钥（推荐大多数人） | 付费订阅 CLI |
|---|---|---|
| 费用 | 按 token 计费，需要单独充值 | 用你已有的订阅额度，不另付费 |
| 速度 | 快 | 慢（每次调用都冷启动 CLI，长书可能几十分钟） |
| 适合 | 长期服务、经常剖析 | 已有 Claude Pro/Max、ChatGPT Plus/Pro、Google AI Pro/Ultra，**只自己用** |
| 部署差异 | 无 | **多一个第 5 步**（以普通用户安装并登录 CLI），第 6 步命令多一个 `SVC_USER=rr` |

两种可以同时配置，在网页下拉菜单里切换。

> [!NOTE]
> **Gemini API CLI（`gemini_api_cli`）算左边这一栏。** 它虽然也是命令行工具，但用的是 AI Studio 的 **API 密钥**、按 token 计费，
> **不消耗** Google AI Pro / Ultra 订阅额度，也不需要登录、不需要 `SVC_USER=rr`；部署时只多做一个 5.5 节（装一个可执行文件）。
> 它和 `gemini` 直连、`agy_cli` 的区别，以及各自的地区规则，见 1.8。

**决定 ②：有没有域名？**

- **没有**：完全可以，先用 `http://服务器IP/` 访问；以后买了域名再补第 11 步（HTTPS）。
- **有**：先到域名服务商那里加一条 **A 记录**，主机记录填 `@`（或 `rr` 之类的子域名），记录值填服务器 IP。解析生效需要几分钟到几小时，可以边部署边等。

> [!IMPORTANT]
> 要对外开放**管理员登录**，强烈建议有域名并配置 HTTPS（第 11 步），否则管理员密码和登录 Cookie 以明文在网络上传输。
> 没有域名又想安全地管理：用 SSH 隧道（第 11 步末尾），访客照常用 IP 浏览。

**决定 ③：服务器配置够不够？**

| 配置 | 结论 |
|---|---|
| 1 核 1 GB 内存、10 GB 硬盘 | 能跑；建议在第 2 步加 2 GB 交换空间（swap），或第 6 步用 `WITH_PDF=0` 不装服务端 PDF |
| 1 核 2 GB 及以上 | 推荐，全部功能 |

> [!IMPORTANT]
> **服务器所在地区决定能用哪些模型。** Gemini、OpenAI、Anthropic 的官方接口**不支持中国大陆和香港地区**，服务器在这些地区会遇到 403 / 地区不支持 / 连接超时；
> 通过 OpenRouter 调用这三家同样受限（地区按账户和使用者所在地判定，不只看服务器 IP），对应的订阅 CLI（Claude Code、Codex、Antigravity）也一样。
> **Gemini API CLI（`gemini-api`）不是例外**：它调用的就是 Gemini 官方接口，地区规则与 `gemini` 直连完全相同（见 1.8）。
> 身处这些地区请改用 **DeepSeek、通义千问、Kimi** 等国内 OpenAI 兼容服务（见 1.5）。

---

## 第 1 步：在自己电脑上准备好模型账号

只需要准备**你选的那一家**。拿到的密钥先存在自己电脑的记事本里，第 7 步再填到服务器上。

### 1.1 怎么选

| 服务商 | `.env` 中写 | 默认模型 | 适合 |
|---|---|---|---|
| **Google Gemini** | `LLM_PROVIDER=gemini` | `gemini-4-argon` | 性价比高，长文档友好，有免费额度可先试 |
| **Gemini API CLI** | `LLM_PROVIDER=gemini_api_cli` | CLI 默认（目前 `gemini-4-hydrogen`） | 和上一行用**同一个密钥、同样计费**，只是改由 Google 官方的 `gemini-api` 命令行发请求（见 1.8、5.5） |
| **OpenAI** | `LLM_PROVIDER=openai` | `gpt-6.1-sol` | 已有 OpenAI 账户；推理稳定 |
| **Anthropic Claude** | `LLM_PROVIDER=anthropic` | `claude-opus-5-5` | 深度长文分析，显式缓存最省 |
| **OpenRouter** | `LLM_PROVIDER=openrouter` | `anthropic/claude-sonnet-5.5` | 一个账户、一个密钥在 Claude / GPT / Gemini 间随意切换；支持支付宝充值 |
| **OpenAI 兼容服务** | `LLM_PROVIDER=openai` + `OPENAI_BASE_URL` | 自填 | 国内服务器（DeepSeek / 通义千问 / Kimi）、本地模型（Ollama） |
| **付费订阅（免 API Key）** | `LLM_PROVIDER=claude_cli` / `codex_cli` / `agy_cli` | CLI 默认 | 已有 Claude Pro/Max、ChatGPT Plus/Pro、Google AI Pro/Ultra，**仅自己用**（见 1.7） |

### 1.2 Google Gemini 密钥

1. 用 Google 账号打开 **https://aistudio.google.com/api-keys**；
2. 点击 **Create API key**（创建 API 密钥），按提示选择或新建一个项目；
3. 复制生成的密钥，稍后填到 `.env` 的 `GEMINI_API_KEY=`。

> [!NOTE]
> - 在 AI Studio 里新建的密钥已自动绑定好权限，直接可用。
> - 如果你用的是在 **Google Cloud 控制台**里自己创建的旧式密钥：Google 已停止接受“无限制”的标准密钥，需要在控制台 → API 和服务 → 凭据 → 编辑该密钥 → **API 限制** 里勾选只允许 **Generative Language API**，否则会报 403。
> - 免费层有速率限制，且免费层的数据可能被用于改进 Google 产品；分析敏感文档请在 AI Studio 中为项目开通结算（付费层）。

### 1.3 OpenAI 密钥

1. 打开 **https://platform.openai.com/api-keys** 并登录；
2. 点击 **Create new secret key**，复制以 `sk-` 开头的密钥（只显示一次），填到 `OPENAI_API_KEY=`；
3. 到 **Settings → Billing** 充值少量余额（API 按量计费，新账户无余额时会报 429）。

> [!WARNING]
> **ChatGPT Plus / Pro 会员不包含 API 额度**。ChatGPT 网页订阅和 API 是两套独立计费，必须在 platform.openai.com 单独充值。想用会员额度请走 1.7 的订阅 CLI。

### 1.4 Anthropic Claude 密钥

1. 打开 **https://console.anthropic.com/settings/keys**；
2. 点击 **Create Key**，复制 `sk-ant-` 开头的密钥，填到 `ANTHROPIC_API_KEY=`；
3. 在 **Billing** 中充值。

### 1.5 OpenAI 兼容服务（DeepSeek / 通义千问 / Kimi / Ollama 等）

在对应平台申请密钥后，`.env` 中这样写（`LLM_PROVIDER` 一律写 `openai`）：

| 服务 | `OPENAI_BASE_URL` | `OPENAI_MODEL` 示例 | 申请密钥 |
|---|---|---|---|
| DeepSeek | `https://api.deepseek.com` | `deepseek-chat` | platform.deepseek.com |
| 通义千问（阿里云百炼） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | 阿里云百炼控制台 |
| Kimi（月之暗面） | `https://api.moonshot.cn/v1` | `kimi-latest` | platform.moonshot.cn |
| 本机 Ollama（免密钥） | `http://localhost:11434/v1` | `qwen3` 等已 `ollama pull` 的模型 | 无需 |

> 模型名以各平台最新文档为准。上下文较短的模型（≤128K）请把 `MAX_DIRECT_CHARS` 调小到 `60000`（8K~32K 的本地小模型调到 `20000`），长书会自动先分块摘要。

> [!TIP]
> 程序会自动适配兼容服务的能力：先尝试“强制工具调用”，对方不支持就降级为“JSON 模式”，再不行就用“提示词约束 JSON”，无需手动设置。

### 1.6 OpenRouter（一个密钥调用 Claude / GPT / Gemini）

1. 打开 **https://openrouter.ai** 注册登录；
2. 进入 **Settings → Credits** 充值（支持信用卡、支付宝、USDC）。按官方规则会收取充值手续费（标准版 5.5%，最低 0.8 美元；加密货币 5%），**token 单价与各厂商官方价格一致**；
3. 进入 **Settings → Keys**（https://openrouter.ai/settings/keys）点击 **Create Key**，复制 `sk-or-` 开头的密钥，填到 `OPENROUTER_API_KEY=`；可以给这个密钥设一个**额度上限**防止超支；
4. 在 **https://openrouter.ai/models** 找到想用的模型，复制带厂商前缀的模型名，填到 `OPENROUTER_MODEL=`：

| 想用 | `OPENROUTER_MODEL=` |
|---|---|
| Claude（均衡，默认） | `anthropic/claude-sonnet-5.5` |
| Claude（最深） | `anthropic/claude-opus-5.5` |
| Gemini | `google/gemini-4-argon`（省钱：`google/gemini-3.8-flash`） |
| GPT | `openai/gpt-6.1-sol`（省钱：`openai/gpt-6-luna`） |

> [!NOTE]
> - 程序对 OpenRouter 做了专门适配：给原文加 `cache_control` 缓存断点（Claude、Gemini 的缓存在 OpenRouter 上必须显式开启，否则每次都按全价读原文），用 `session_id` 让同一文档的请求固定走同一上游以保持缓存命中，并要求只路由到支持工具调用的上游。自检时会显示 OpenRouter 实际扣费金额。
> - 建议在 **Settings → Privacy** 中关闭允许训练的上游（OpenRouter 默认不记录提示词内容）。
> - OpenRouter **不能绕过地区限制**：OpenAI、Anthropic、Google 的模型在 OpenRouter 上同样执行这些厂商的地区政策，账户被判定在不支持地区（如中国大陆、香港）时会返回 403。

### 1.7 用付费订阅，不用 API Key（Claude Pro/Max · ChatGPT Plus/Pro · Google AI Pro/Ultra）

程序在后台运行**服务器上已登录的官方命令行工具（CLI）**，消耗的是你的**订阅额度**。这一步只需确认你的订阅档位；**安装和登录在第 5 步做**（必须用普通用户，不能用 root）。

| 你的订阅 | 用哪个 CLI | `.env` 中写 |
|---|---|---|
| Claude **Pro / Max**（或 Team / Enterprise 席位） | Claude Code | `LLM_PROVIDER=claude_cli` |
| ChatGPT **Plus / Pro**（或 Business / Enterprise / Edu） | OpenAI Codex CLI | `LLM_PROVIDER=codex_cli` |
| **Google AI Pro / Ultra**（个人 Google 账号） | Antigravity CLI（`agy`） | `LLM_PROVIDER=agy_cli` |

> [!IMPORTANT]
> - **免费版不行**：Claude 免费版不含 Claude Code；ChatGPT 免费版的 Codex 额度很少，跑不完一次完整分析。
> - **Gemini CLI 已不支持个人订阅**：从 2026-06-18 起，Gemini CLI 不再为 Google AI Pro / Ultra / 免费个人账号的 “Login with Google” 提供服务（只剩付费 API 密钥和 Code Assist 企业版许可）。Google 个人订阅请用 **Antigravity CLI**（`agy_cli`）。
> - **仅限本人使用**：订阅登录是给你个人用的，不要做成公共服务。本程序里只有管理员能发起分析、访客只能浏览，所以对外开放时**务必设置管理员**（第 9 步）。程序不会去自动操作网页版聊天界面，那样做违反各家服务条款。

**限制**（决定之前请了解）：
- **慢**：每次调用都要冷启动 CLI 并完整读一遍原文，一次完整分析要 7~15 次调用，长书可能需要几十分钟。单次超时由 `CLI_TIMEOUT` 控制（默认 1200 秒）。
- **额度**：消耗的是订阅的 5 小时 / 每周额度，与你平时在网页或 App 里的使用共享。长书多轮反身很容易触顶，可以把“反身轮数”调到 1~2，或换更轻的模型。
- **上下文**：订阅里的模型上下文可能比 API 版小。遇到“上下文超长”时，调小 `MAX_DIRECT_CHARS`（如 `120000`）。
- **单人**：一台机器一个登录账号，适合自己用，不适合多人同时提交。

工作原理（空临时目录、禁用工具、移除 API 密钥环境变量等）见[附录 C](#附录-c订阅-cli-的工作方式)。

### 1.8 Google 的三条路线：`gemini` / `gemini_api_cli` / `agy_cli`，以及地区限制

现在有三个入口都能让本程序用上 Gemini 模型。名字很像，认证、计费和**地区怎么判定**却不一样：

| | `gemini`（直连） | `gemini_api_cli`（Gemini API CLI） | `agy_cli`（Antigravity CLI） |
|---|---|---|---|
| 是什么 | 本程序直接请求 Gemini API | Google 官方命令行 `gemini-api`（目前 Beta）：本程序调用它，它再请求 Gemini API（Interactions API） | Google 的编程助手命令行 `agy` |
| 认证 | AI Studio **API 密钥** | **同一个** API 密钥 | Google **账号登录** |
| 计费 | 按 token（有免费层） | 按 token，价格与直连相同 | 消耗 Google AI Pro / Ultra **订阅额度** |
| 地区怎么判定 | 看**发出请求的机器**（你的服务器）在哪 | 同左 | 看**账号**有没有资格（Google 账号关联的国家 / 地区），再加访问来源 |
| 被拒时的报错 | `400 FAILED_PRECONDITION`：`User location is not supported for the API use.` | 同左 | `Eligibility check failed: Your current account is not eligible for Antigravity, because it is not currently available in your location` |
| 服务器上要装什么 | 不用装 | 一个可执行文件（5.5 节），**不需要登录** | 以 rr 安装并登录（第 5 步） |
| 速度 | 快 | 应与直连相近：一次纯模型调用，只多启动一个进程（未实测） | 慢（每次冷启动编程助手） |

**之前 `agy` 提示“你所在的地区不可用”，换成 `gemini-api` 能解决吗？** 看卡在哪一层：

| 你的情况 | 结论 |
|---|---|
| 服务器在 Google 支持的地区（美国、日本、新加坡、台湾等），只是 **Google 账号**被判定没有 Antigravity 资格 | **能用。** `gemini-api` 和 `gemini` 直连都不检查账号资格，只认 API 密钥和请求来源地区。代价是改成 API 按量计费，**用不上订阅额度**。另外要知道：这种情况下 `gemini` 直连本来就能用，`gemini_api_cli` 并没有比它多解决什么 |
| 服务器本身在不支持的地区（中国大陆、香港、澳门等） | **不能。** `gemini-api` 调用的是同一个 Gemini API、执行同一份地区清单，照样返回 `User location is not supported`。请把服务部署到受支持地区的服务器，或改用 1.5 的国内兼容服务 |

> [!NOTE]
> - 受支持地区以 Google 官方清单为准：https://ai.google.dev/gemini-api/docs/available-regions （清单里目前**没有**中国大陆、香港、澳门）。
> - `gemini-api` **不是订阅入口**：它不会用到 Google AI Pro / Ultra 的额度，账单走 AI Studio 项目的 API 计费。
> - 想继续用订阅额度（`agy_cli`）：账号资格由 Google 判定，只能按 Antigravity 报错页给出的官方流程申请更正账号关联的国家 / 地区，本程序帮不上忙。

**`gemini` 和 `gemini_api_cli` 选哪个？** 密钥、价格、地区规则都一样，大多数情况用 **`gemini` 直连**就够了：少装一个东西，也不受“命令行后端同一时间只跑一个调用”的限制。
`gemini_api_cli` 适合：想让请求统一经 Google 官方工具发出；已经在服务器上用 `gemini-api configure` 管理密钥；或者想把两条路线放在一起对比。
两者可以同时配置，在网页菜单里切换，也可以用“多模型对比”并排比较。

---

# 部署篇

## 第 2 步：登录 VPS，更新系统（🔑 root）

### 2.1 登录

💻 在自己电脑上打开 PowerShell（Windows 键 → 输入 PowerShell）或“终端”（Mac），执行：

```bash
ssh root@1.2.3.4
```

- 第一次连接会问 `Are you sure you want to continue connecting (yes/no)?`，输入 `yes` 回车；
- 然后输入 VPS 控制台给你的 root 密码（屏幕不显示，输完回车）。
- 看到 `root@主机名:~#` 就是登录成功了。

> [!NOTE]
> **有的云服务商（AWS、Oracle、腾讯云轻量等）给的不是 root，而是 `ubuntu` 用户。** 那就把 `ubuntu` 当作本教程的 `rr`：
> 用 `ssh ubuntu@1.2.3.4` 登录，**跳过第 3 步**（它已经有 sudo 权限），本步和第 3 步里标 🔑 的命令前面加 `sudo`，文中所有 `rr` 换成 `ubuntu`。

### 2.2 确认系统版本

```bash
cat /etc/os-release | head -3      # 应看到 Ubuntu 24.04（或 22.04）
```

### 2.3 更新系统、安装基础工具

```bash
apt update                         # 刷新软件源列表
apt upgrade -y                     # 升级已安装的软件（全新系统可能要几分钟）
apt install -y unzip curl ca-certificates nano
```

> [!TIP]
> - 升级中途如果出现**紫色 / 粉色的全屏对话框**：问“哪些服务需要重启”时直接按回车（保持默认）；问是否用新版本替换某个配置文件（如 `sshd_config`）时，选**保留当前版本**（keep the local version，也是默认项）。
> - 提示 `Could not get lock /var/lib/dpkg/lock-frontend`：新开的服务器在后台自动更新，**等 3~5 分钟**再执行同一条命令即可，不要删锁文件。

### 2.4 （可选）设置时区

服务日志、报告时间会用到系统时区：

```bash
timedatectl set-timezone Asia/Shanghai   # 换成你所在的时区
```

### 2.5 （小内存服务器建议）加 2 GB 交换空间

先看内存：`free -h`。`Mem` 一行的 total 小于 2 GB、`Swap` 为 0 时建议执行：

```bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab     # 开机自动启用
free -h                                             # Swap 一行应显示 2.0Gi
```

### 2.6 需要时重启一次

```bash
[ -f /var/run/reboot-required ] && echo "需要重启" || echo "不用重启"
```

显示“需要重启”就执行 `reboot`，等 1 分钟后重新 `ssh root@1.2.3.4` 登录。

---

## 第 3 步：创建普通用户 rr（🔑 root）

> [!IMPORTANT]
> **为什么不直接用 root？**
> - 日常操作用普通用户 + `sudo` 更安全，也是 Ubuntu 的标准做法；
> - **用付费订阅 CLI 时这一步是必须的**：CLI 的登录信息保存在“安装它的用户”的家目录里。用 root 装，登录信息就在 `/root`，
>   而网页服务不应该以 root 运行，它进不去 `/root`，会报“找不到命令行工具 /root/.local/bin/codex … 无权访问该路径”。
>   先建好普通用户、之后**所有操作都用它**，这个问题从源头上就不会出现。

```bash
adduser rr                 # 按提示设置 rr 的密码（输两次）；Full Name 等其余问题直接回车，最后输入 Y
usermod -aG sudo rr        # 让 rr 可以用 sudo（执行管理命令时输入的是 rr 自己的密码）
```

（可选）如果你是用 **SSH 密钥**登录 root 的，让 rr 也能用同一把密钥直接登录：

```bash
rsync --archive --chown=rr:rr ~/.ssh /home/rr
```

**切换到 rr 试一下：**

```bash
su - rr                    # 提示符变成 rr@主机名:~$
sudo whoami                # 输入 rr 的密码，应输出 root —— 说明 sudo 可用
exit                       # 回到 root（第 4 步上传文件后再切过来）
```

> 以后登录服务器，可以 `ssh rr@1.2.3.4` 直接登录 rr（服务器允许密码登录或已复制密钥时），也可以照旧 `ssh root@1.2.3.4` 再 `su - rr`。两种都行。

---

## 第 4 步：上传并解压代码包

### 4.1 上传（💻 自己电脑）

在**自己电脑**上新开一个 PowerShell / 终端窗口（不要在已登录服务器的窗口里执行），进入代码包所在的文件夹，例如下载目录：

```bash
cd ~/Downloads                                   # Windows 一般是 cd $HOME\Downloads
scp reflexive-reader.zip root@1.2.3.4:/home/rr/
```

> 不习惯命令行的话，Windows 可以用 WinSCP、Mac 可以用 Cyberduck，用 root 登录后把 zip 拖到 `/home/rr/` 目录。

### 4.2 交给 rr，并解压（🔑 root → 👤 rr）

回到已登录服务器的窗口：

```bash
chown rr:rr /home/rr/reflexive-reader.zip       # 🔑 root：文件归 rr 所有
su - rr                                         # 切换到 rr，下面都是 👤 rr
unzip reflexive-reader.zip
cd reflexive-reader
ls -a
```

应当看到 `app/  static/  examples/  deploy/  run.sh  requirements.txt  .env.example  DEPLOY_UBUNTU.md` 等。

> [!NOTE]
> `~/reflexive-reader` 只是**安装源**：第 6 步会把程序复制到 `/opt/reflexive-reader` 运行，记录保存在 `/var/lib/reflexive-reader`。
> 以后升级时，这个目录可以直接换成新版本，不会影响已有的数据。

**用 API 密钥的，跳过第 5 步，直接到第 6 步。**

---

## 第 5 步：（仅订阅 CLI / gemini-api）安装命令行工具（👤 rr）

> 只打算用 **Gemini API CLI**（`gemini_api_cli`）的：直接跳到 **5.5**，它用 API 密钥，不需要登录。

订阅 CLI（5.1 ~ 5.4）：确认提示符是 `rr@主机名:~$`（不是 `root@…#`）。不是的话先执行 `su - rr`。**只装你订阅的那一个。**下面以 **Codex（ChatGPT Plus/Pro）** 为例，Claude Code 和 agy 的写法见 5.4 的表格。

### 5.1 安装（装到 `~/.local/bin`，不需要 sudo）

```bash
curl -fsSL https://chatgpt.com/codex/install.sh | sh
source ~/.profile               # 让当前终端认出 ~/.local/bin
which codex                     # ★ 应输出 /home/rr/.local/bin/codex —— 把这个路径记下来，第 7 步要用
```

> 输出的是 `/root/...`？说明你还在 root 身份，执行 `exit` 或 `su - rr` 后重来。
> `which` 没有输出？关掉终端重新登录（或再执行一次 `source ~/.profile`）后再试。

### 5.2 登录（服务器没有浏览器也没关系）

```bash
codex login --device-auth       # 终端显示一个网址和设备码
```

在**自己电脑或手机**的浏览器里打开那个网址，登录你的 ChatGPT 账号并输入设备码。授权完成后终端会提示登录成功。

> [!TIP]
> - 网页如果提示需要先在 ChatGPT 的安全设置里允许设备码登录，按提示开启后重试。
> - 设备码方式实在不行时的备用办法：💻 在自己电脑上用 `ssh -L 1455:localhost:1455 root@1.2.3.4` 登录服务器，`su - rr` 后执行 `codex login`，
>   把终端打印的网址复制到自己电脑的浏览器里打开，登录完成后浏览器会经隧道回传给服务器上的 CLI。

### 5.3 确认已登录

```bash
codex login status              # 应显示 Logged in using ChatGPT
```

### 5.4 Claude Code / Antigravity CLI 的写法

| CLI | 安装（👤 rr） | 登录 | 检查是否已登录 | 记下路径 |
|---|---|---|---|---|
| Codex CLI | `curl -fsSL https://chatgpt.com/codex/install.sh \| sh` | `codex login --device-auth` | `codex login status` | `which codex` |
| Claude Code | `curl -fsSL https://claude.ai/install.sh \| bash`（不需要 Node.js） | `claude`（按提示选订阅账号登录，或 `claude auth login`） | `claude auth status` | `which claude` |
| Antigravity CLI | `curl -fsSL https://antigravity.google/cli/install.sh \| bash` | `agy`（首次运行走 Google 登录，并询问是否信任当前文件夹） | `agy -p "你好"` 能回答即可 | `which agy` |

安装后都要 `source ~/.profile`。Claude Code 和 agy 在没有浏览器的服务器上会打印一个网址：复制到自己电脑的浏览器里登录授权，再把页面给出的验证码粘回终端。
Codex 也可以用 npm 安装（`npm i -g @openai/codex`，需要 Node.js 18+），用上面的一行脚本更省事。

> [!WARNING]
> **已经用 root 装过、登录过 CLI 了怎么办？**（例如 `which codex` 曾输出 `/root/.local/bin/codex`）
> 不用卸载，也不用复制：按本步**以 rr 重新安装、重新登录一遍**即可，root 那份和 rr 这份互不影响。然后第 6 步用 `SVC_USER=rr` 安装、第 7 步填 `/home/rr/...` 的路径。
> 如果之前已经按默认方式装过服务，照样在 `~/reflexive-reader` 里执行第 6 步的命令重装一次，`.env` 和记录都会保留。
> - **不要**执行 `chmod 755 /root` 或把 `/root/.codex` 复制给别的用户：前者把 root 的家目录暴露给所有用户，后者登录信息刷新后会失效；
> - 也可以 `SVC_USER=root` 让服务直接以 root 运行（立刻能用），但对外提供网页的进程拥有 root 权限，**不推荐**。

### 5.5 Gemini API CLI（`gemini-api`）：只装、不登录

只有打算用 `LLM_PROVIDER=gemini_api_cli` 时才需要这一节。它用 API 密钥，**不需要登录，也不需要 `SVC_USER=rr`**：
只用它（没有订阅 CLI）的话，上面的 5.1 ~ 5.4 都跳过，第 6 步按“API 密钥”那两行安装。

把它装到所有用户都能执行的 `/usr/local/bin`：

```bash
curl -fsSL https://raw.githubusercontent.com/google-gemini/gemini-api-cli/main/scripts/install.sh | sudo env GEMINI_VERSION=v0.5.0 bash
gemini-api --version            # 应输出版本号
which gemini-api                # ★ 应输出 /usr/local/bin/gemini-api，第 7 步要用
```

不联网先确认它能正常工作（`--dry-run` 只校验参数并打印将要发出的请求，不会真的调用，也不花钱）：

```bash
gemini-api generate "你好" --dry-run
```

> [!NOTE]
> - **为什么固定版本**：`gemini-api` 目前是 Beta，官方说明可能出现不兼容的改动并建议固定版本。`v0.5.0` 是本程序对照源码核对过请求格式的版本。
>   想装最新版就去掉 `env GEMINI_VERSION=v0.5.0`；以后升级 = 换个版本号把这条命令再执行一次，然后跑一遍第 8 步的自检。
> - **为什么要 `sudo`**：不加的话，安装脚本在没有写权限时会装到当前用户的 `~/.local/bin`，默认的服务用户 `reflexive` 进不去。
> - **不想用管道执行脚本**：到 https://github.com/google-gemini/gemini-api-cli/releases 下载与服务器架构对应的 Linux 压缩包，解压后执行 `sudo install -m 755 gemini-api /usr/local/bin/`。
> - **密钥不在这里配置**：第 7 步写进 `.env` 的 `GEMINI_API_KEY`，程序每次调用时传给它。（`.env` 里没填时，它才会去读 `gemini-api configure` 保存的密钥。）

---

## 第 6 步：一键安装（👤 rr，在 `~/reflexive-reader` 目录里）

### 6.1 按你的情况选一条命令

```bash
cd ~/reflexive-reader
```

| 你的情况 | 执行 |
|---|---|
| API 密钥 · 还没有域名（先用 IP 访问） | `sudo WITH_NGINX=1 bash deploy/install_ubuntu.sh` |
| API 密钥 · 有域名 | `sudo WITH_NGINX=1 DOMAIN=example.com bash deploy/install_ubuntu.sh` |
| 订阅 CLI · 还没有域名 | `sudo SVC_USER=rr WITH_NGINX=1 bash deploy/install_ubuntu.sh` |
| 订阅 CLI · 有域名 | `sudo SVC_USER=rr WITH_NGINX=1 DOMAIN=example.com bash deploy/install_ubuntu.sh` |

可以在上面任一条命令的 `sudo` 后面再加：

| 加上 | 作用 |
|---|---|
| `WITH_PDF=0` | 不装服务端 PDF 排版（省约 300 MB，适合 1 GB 小内存，或国内网络下载 Chromium 失败时）；导出 PDF 时改用浏览器“打印 → 另存为 PDF”，内容相同 |
| 去掉 `WITH_NGINX=1` | 不装 Nginx、不对外开放，只通过 SSH 隧道自己用（第 11 步末尾） |

> `sudo` 会要求输入 **rr 的密码**。`SVC_USER=rr` 的意思是“服务以 rr 身份运行”，这样它才能用到你在第 5 步以 rr 登录的 CLI。
> API 模式不加 `SVC_USER`，脚本会自动创建一个不能登录的专用系统用户 `reflexive` 来运行服务，更安全。
> **Gemini API CLI（`gemini_api_cli`）按“API 密钥”那两行安装**，同样不加 `SVC_USER`：它不需要读取任何用户的登录信息。

### 6.2 脚本做了什么（耐心等 5~15 分钟）

1. `apt-get update`，安装 Python 3、venv、pip、rsync（Ubuntu 24.04 自带 Python 3.12，要求 ≥ 3.10）；
2. 把程序复制到 **`/opt/reflexive-reader`**；
3. 创建运行用户（默认 `reflexive`；指定了 `SVC_USER` 就用它）；
4. 建 Python 虚拟环境、安装依赖；
5. `WITH_PDF=1`（默认）时安装中文字体、Playwright 与无头 Chromium（放在 `/opt/reflexive-reader/.playwright`）。**这一步失败不会中断安装**，只是 PDF 改用浏览器打印；
6. 生成配置文件 `/opt/reflexive-reader/.env`（从 `.env.example` 复制），并写入 `DATA_DIR=/var/lib/reflexive-reader`；
7. 剖析记录目录 **`/var/lib/reflexive-reader`**（与程序分离，升级不受影响）；
8. 注册为开机自启的系统服务 `reflexive-reader` 并启动（只监听本机 `127.0.0.1:8000`）；
9. `WITH_NGINX=1` 时安装 Nginx，用 80 端口对外提供网页（已调大上传上限、转发真实 IP）。

### 6.3 看到这些就算成功

- 中间有一段 `systemctl status` 输出，含绿色的 **`active (running)`**；
- 最后打印 **`✓ 安装完成（服务运行用户：…）`** 和一份“接下来按文档第 7 ~ 11 步”的提示。

> 此时服务已经在跑了，但还没填密钥、没设管理员，先别急着打开网页，继续第 7 步。
> 安装失败看“常见问题 · 部署过程”；`pip install` 很慢时也在那里。

---

## 第 7 步：编辑配置 `.env`，然后重启（👤 rr）

```bash
sudo nano /opt/reflexive-reader/.env
```

`nano` 用法：方向键移动光标；`Ctrl + W` 输入关键字回车可**查找**（例如找 `GEMINI_API_KEY`）；改完按 `Ctrl + O` → 回车保存，`Ctrl + X` 退出。

> 文件里已经列好了所有配置项，分成“第 1 步 选服务商 / 第 2 步 填密钥 / 第 3 步 访问权限……”几节（这是 `.env` 文件自己的小节编号，和本教程的步骤号无关）。
> **找到对应的那一行，在等号后面填值**，不要另起一行重复写同一个配置项。等号后面**不要加引号、不要有空格**。

### 7.1 API 密钥模式：只需改两行

按你在第 1 步选的服务商，参照下面**任意一种**：

```ini
# 用 Gemini
LLM_PROVIDER=gemini
GEMINI_API_KEY=AIzaSy……你的密钥

# 或者用 OpenAI
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-proj-……你的密钥

# 或者用 Claude
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-……你的密钥

# 或者用 OpenRouter（模型名带厂商前缀）
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=sk-or-v1-……你的密钥
OPENROUTER_MODEL=google/gemini-4-argon

# 或者用 DeepSeek（OpenAI 兼容）
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-……DeepSeek 的密钥
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_MODEL=deepseek-chat

# 或者用 Gemini API CLI（先做完 5.5 节；密钥和“用 Gemini”是同一个）
LLM_PROVIDER=gemini_api_cli
GEMINI_API_KEY=AIzaSy……你的密钥
GEMINI_API_CLI_PATH=/usr/local/bin/gemini-api
```

> `LLM_PROVIDER` 留空时，程序会自动使用**已填写密钥的那一家**（只填了 `GEMINI_API_KEY` 时选的是 `gemini` 直连；要用 `gemini_api_cli` 必须明确写出来）。
> `gemini_api_cli` 的模型：`GEMINI_API_CLI_MODEL=` 留空用 CLI 默认（目前 `gemini-4-hydrogen`）；想和直连保持一致就填 `gemini-4-argon`。

### 7.2 订阅 CLI 模式：改两行，路径必须是绝对路径

以 Codex 为例（路径就是第 5 步 `which codex` 的输出）：

```ini
LLM_PROVIDER=codex_cli
CODEX_CLI_PATH=/home/rr/.local/bin/codex
```

| CLI | `LLM_PROVIDER=` | 路径配置项 | 可选：模型 |
|---|---|---|---|
| Codex | `codex_cli` | `CODEX_CLI_PATH=/home/rr/.local/bin/codex` | `CODEX_CLI_MODEL=`（留空用 CLI 默认） |
| Claude Code | `claude_cli` | `CLAUDE_CLI_PATH=/home/rr/.local/bin/claude` | `CLAUDE_CLI_MODEL=sonnet` / `opus` |
| Antigravity | `agy_cli` | `AGY_CLI_PATH=/home/rr/.local/bin/agy` | `AGY_CLI_MODEL=`（`agy models` 查看可用名，如 `gemini-4-argon-high`） |

> 系统服务的 PATH 里没有 `~/.local/bin`，所以**必须写绝对路径**，只写 `codex` 会找不到。
> `gemini_api_cli` 不属于订阅 CLI（不用登录、不用 `SVC_USER`），写法见 7.1 的最后一种。

### 7.3 （可选）网页上同时提供多家

想在网页下拉菜单里切换多家（例如订阅 CLI + Gemini API），再加一行：

```ini
LLM_PROVIDERS=codex_cli,gemini       # 逗号分隔，第一个为默认；*_cli 必须写进这里（或设为 LLM_PROVIDER）才会出现在菜单里
# LLM_PROVIDERS=gemini,gemini_api_cli   # 例：Gemini 直连 + Gemini API CLI 并排放进菜单（gemini_api_cli 同样不会自动出现）
```

这一项以后也可以在网页“⚙ 设置”里改，免重启。详见使用篇“切换 / 更换模型”。

### 7.4 重启使配置生效

```bash
sudo systemctl restart reflexive-reader
sudo systemctl status reflexive-reader      # 看到绿色 active (running)，按 q 退出
```

---

## 第 8 步：自检（👤 rr）

```bash
cd /opt/reflexive-reader
```

| 模式 | 执行 |
|---|---|
| API 密钥、Gemini API CLI（服务用户 `reflexive`） | `sudo -u reflexive .venv/bin/python -m app.check` |
| 订阅 CLI（服务用户 `rr`，就是你自己） | `.venv/bin/python -m app.check` |

API 模式正常输出类似：

```
数据目录：/var/lib/reflexive-reader
前端可选服务商：Google Gemini
[1/4] Python 3.12.3 ✓
[2/4] 依赖包 ✓
[3/4] 配置 ✓ 服务商=Google Gemini  模型=gemini-4-argon  密钥=AIzaSy…x9Qk
      接口=https://generativelanguage.googleapis.com/v1beta
[4/4] 调用 Google Gemini（结构化输出测试）… ✓ 模型回复：连通
      本次用量：输入 52 tokens，输出 118 tokens

[PDF 导出] ✓ 服务端排版（Chromium …）
           中文字体 ✓
```

- 第 4 项会**真实调用一次模型**并检验结构化输出，四项都是 `✓` 就说明配置完全正确。出现 `✗` 时自检会直接给出原因，也可查“常见问题”。
- 订阅 CLI 模式会显示 CLI 路径、版本和登录状态，再真实调用一次。Claude Code 还会显示“等价 API 费用”，这只是估算，订阅内不会另外扣费。
- Gemini API CLI（`gemini_api_cli`）的第 3 项多两行，显示命令路径、版本和密钥来源，末尾提示它按 API 用量计费：
  ```
  [3/4] 配置 ✓ 服务商=Gemini API CLI（API 密钥）  模型=default
        命令=/usr/local/bin/gemini-api  版本=…
        凭据：GEMINI_API_KEY=AIzaSy…x9Qk（.env / 环境变量，按 API 用量计费）
  [4/4] 调用 Gemini API CLI（API 密钥）（结构化输出测试）… ✓ 模型回复：连通
  ```
  第 4 项报 `User location is not supported` 就是服务器所在地区不受支持（见 1.8），不是配置写错了。
- 最后一行 `[PDF 导出]` 只是提示，不影响使用；显示“未启用”时网页会改用浏览器打印，想补装见使用篇“导出 HTML / PDF”。
- 配置了多家时，加 `--all` 逐个检查：`sudo -u reflexive .venv/bin/python -m app.check --all`。

---

## 第 9 步：设置管理员（👤 rr）

只有管理员能上传、选模型、发起剖析；访客无需登录，只能浏览和导出。

```bash
cd /opt/reflexive-reader
sudo -u reflexive .venv/bin/python -m app.users add admin     # API 模式
.venv/bin/python -m app.users add admin                       # 订阅 CLI 模式（服务用户就是 rr）
```

按提示输入两次密码（至少 8 位，屏幕不显示）。**立即生效，不用重启。** `admin` 可以换成任何用户名，也可以多加几个。

> 也可以改为在 `.env` 里写 `APP_PASSWORD=`（用户名是 `APP_USER`，默认 `admin`），改完要重启服务。
> 不设置任何管理员时，只有“本机访问”（SSH 隧道）能上传和剖析，其他人都是访客。详见使用篇“访问权限”。

---

## 第 10 步：开放防火墙和安全组，打开网站

### 10.1 系统防火墙 ufw（👤 rr）

全新的 Ubuntu 默认装了 ufw 但**没有启用**。建议启用，但**顺序不能错**：

```bash
sudo ufw allow OpenSSH        # ① 必须先放行 SSH，否则启用后你会被关在门外
sudo ufw allow 'Nginx Full'   # ② 放行网页 80 / 443（第 6 步没装 Nginx、只用 SSH 隧道的跳过这行）
sudo ufw enable               # ③ 启用，提示时输入 y
sudo ufw status               # 应看到 OpenSSH 和 Nginx Full 都是 ALLOW
```

> [!CAUTION]
> SSH 端口不是 22 的（有的服务商会改），第 ① 步改为 `sudo ufw allow 你的端口/tcp`。
> 万一已经被关在门外：用云服务商控制台里的“网页终端 / VNC 登录”进去，执行 `ufw allow OpenSSH` 或 `ufw disable`。

### 10.2 云服务商安全组（在服务商的网页控制台里操作）

阿里云、腾讯云、AWS、GCP、Oracle 等在系统之外还有一层“**安全组 / 防火墙**”：在控制台里**放行入方向 TCP 80 和 443 端口**。
很多“网页打不开”的问题就出在这一步。

### 10.3 打开网站，第一次使用

在自己电脑的浏览器打开 **`http://1.2.3.4/`**（有域名且已解析的，打开 `http://example.com/`）：

1. 不用登录就能看到页面——这就是**访客视角**：只能浏览已完成且对访客可见的记录、导出报告；
2. 点侧栏底部 **“管理员登录”**，输入第 9 步的用户名和密码，上传表单和“开始五阶剖析”按钮就出现了；
3. 左侧“剖析记录”里有内置示例“治堵，先要把路修够”，先看看报告长什么样；然后上传一个文件试试（PDF / EPUB / DOCX / TXT / Markdown / HTML、网址或直接粘贴）；
4. 侧栏底部 **“⚙ 设置”**：默认模型、候选模型、反身轮数、访客权限等常改参数都在这里，**保存即生效、不用重启**。

---

## 第 11 步：配置 HTTPS（有域名时，强烈建议）

前提：域名的 A 记录已经指向服务器 IP（💻 在自己电脑上 `ping example.com` 显示的是你的服务器 IP），安全组已放行 80 和 443。

**如果第 6 步安装时没有写 `DOMAIN=`**，先补上（👤 rr，在 `~/reflexive-reader` 里；订阅 CLI 模式会自动沿用服务用户 `rr`）：

```bash
cd ~/reflexive-reader
sudo WITH_NGINX=1 DOMAIN=example.com bash deploy/install_ubuntu.sh
```

然后申请证书：

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d example.com
```

按提示输入邮箱、同意条款（输入 `Y`），certbot 会自动配置证书和自动续期。之后访问 **`https://example.com/`**。

> 上 HTTPS 后登录 Cookie 自动带 `Secure`（`COOKIE_SECURE=auto`），管理员密码不再以明文传输。
> 以后升级重跑安装脚本时，脚本检测到 certbot 的配置会**保留原样**，HTTPS 不会丢。

### 没有域名、也不想开放管理？用 SSH 隧道

💻 在**你自己的电脑**上执行：

```bash
ssh -L 8000:127.0.0.1:8000 rr@1.2.3.4          # 或 root@1.2.3.4
```

保持这个窗口不关，在自己电脑的浏览器打开 http://localhost:8000 即可。经 SSH 隧道的访问对程序来说就是“本机访问”：没设置任何管理员时，它自动拥有管理权限。
这样可以**不设置管理员**、也不在公网暴露登录入口，而访客照常通过 `http://1.2.3.4/` 浏览。

---

## ✅ 部署完成检查清单

| 检查 | 怎么确认 |
|---|---|
| 服务在跑 | `sudo systemctl status reflexive-reader` 显示 `active (running)` |
| 模型可用 | 第 8 步自检四项全是 `✓` |
| 订阅 CLI（如用） | `which codex` 是 `/home/rr/...`，`.env` 里是同一个绝对路径，服务用户是 `rr`（安装完成时会打印“服务运行用户：rr”） |
| 有管理员 | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.users list`（订阅 CLI 模式去掉 `sudo -u reflexive`） |
| 外网能打开 | 用手机流量打开 `http://1.2.3.4/` 能看到页面 |
| 管理员能剖析 | 登录后能上传、能看到“开始五阶剖析” |
| HTTPS（如有域名） | `https://example.com/` 地址栏有锁 |
| 记得备份 | 资料库页“备份全部（ZIP）”，见维护篇 |

---

# 使用篇

> 下文的服务器命令都在 `/opt/reflexive-reader` 里、以 👤 rr 执行，并以 API 模式的服务用户 `reflexive` 为例；
> **订阅 CLI 模式把 `sudo -u reflexive` 去掉**（或写成 `sudo -u rr`）。本机试用（附录 A）则在程序目录里直接执行 `.venv/bin/python …`。

## 访问权限：访客浏览、管理员剖析

网址可以放心分享：别人能看你已经剖析好的报告，却**动不了你的 API / 订阅额度**。

### 两种身份

| 身份 | 怎么进入 | 能做什么 | 不能做什么 |
|---|---|---|---|
| **访客** | 打开网址即可，无需登录 | 浏览资料库中**已完成且访客可见**的记录（搜索、分面、对比视图）；导出 Markdown / JSON / HTML / PDF | 上传、选模型、开始 / 重跑 / 取消剖析、模型状态检测、导入、删除、整理；看原文全文（默认）；看运行日志、错误详情、备注 |
| **管理员** | 侧栏底部“管理员登录” | 原来的全部功能，加上设置每条记录“访客可见 / 仅管理员可见”、“⚙ 设置”页 | — |

> [!NOTE]
> **导出不耗 token**：Markdown / JSON / HTML 直接由已保存的结果生成；PDF 由服务器上的无头 Chromium 把同一份 HTML 排版（或浏览器打印），都**不调用任何模型**。

**为什么没有“注册”和数据库？** 能花钱的只有“发起剖析”这一个动作，它只该交给你信任的少数人；其余人只读。
所以只需要“少数管理员 + 免登录访客”两种身份：管理员账号放在 `.env` 或一个 JSON 文件里，记录仍是数据目录里的 `jobs/*.json` + `index.json` 索引（几千条也秒开），
不需要注册流程、邮箱验证，也不需要数据库的安装、迁移和备份。

### 设置管理员（不开放注册）

两种方式，可同时使用：

```bash
# ① .env（改完要重启服务）
APP_USER=admin
APP_PASSWORD=一个足够长的密码            # 也可以写 scrypt 哈希，避免明文：.venv/bin/python -m app.users hash

# ② 命令行（立即生效，无需重启；服务器上先 cd /opt/reflexive-reader 并在命令前加 sudo -u reflexive）
.venv/bin/python -m app.users add 张三        # 新增（交互输入两次密码，至少 8 位）
.venv/bin/python -m app.users passwd 张三     # 改密码
.venv/bin/python -m app.users del 张三        # 删除
.venv/bin/python -m app.users list            # 列出全部管理员
.venv/bin/python -m app.users logout-all      # 让所有浏览器退出登录（更换签名密钥）
```

- 命令行账号保存在数据目录的 `users.json`（只存 **scrypt** 哈希，权限 600）；与 `APP_USER` 同名时以 `users.json` 为准。
- **一个管理员都没配置时**：只有本机访问（`127.0.0.1`，包括 SSH 隧道）拥有管理权限，其他人都是访客。适合“自己在服务器上跑、只分享结果”的用法。

### 登录安全

- 登录状态是**签名 Cookie**（HMAC-SHA256，HttpOnly、SameSite=Lax，HTTPS 下自动 `Secure`），有效期 `SESSION_DAYS`（默认 14 天）。
  签名密钥留空时自动生成在数据目录的 `secret.key`。
- **改密码或删除账号后，该账号所有已登录的浏览器立即失效**；`app.users logout-all` 让所有人失效。
- 同一 IP 在 `LOGIN_LOCK_MINUTES`（15）分钟内失败 `LOGIN_MAX_FAILURES`（5）次，暂停登录直到时间窗口过去。
- **拒绝跨站提交**：所有修改类请求都要来自本站页面（检查 `Sec-Fetch-Site` / `Origin` / `Referer`），别的网站无法借你的登录状态发起剖析或删除。
- 经 Nginx 时，访客 IP 取自 `X-Real-IP` / `X-Forwarded-For`，但只采信来自 `TRUSTED_PROXIES`（默认本机）的这些请求头，伪造无效。

### 记录对访客是否可见

- 报告页顶部“设为仅管理员可见 / 设为访客可见”；资料库勾选多条后用批量栏的“👁 设为访客可见 / 🔒 设为仅管理员可见”。
  资料库左侧还有“访客可见性”分面，方便检查哪些是公开的。
- 没单独设置过的记录（包括升级前的旧记录）按 `DEFAULT_VISIBILITY`：`public`（默认）= 访客可见，`private` = 仅管理员。内置示例总是可见。
- 进行中或失败的记录永远不对访客显示；对访客不可见的记录，访客按 ID 访问也只会得到“不存在”。
- 同一原文的多模型对比：访客只能看到其中对访客可见的那几条。

### 相关配置（`.env` 的“第 3 步 访问权限”小节，均有默认值）

| 配置 | 默认 | 含义 |
|---|---|---|
| `PUBLIC_ACCESS` | `1` | `0` = 整站私有：未登录只能看到登录页 |
| `PUBLIC_SOURCE_TEXT` | `0` | 访客能否看 / 下载上传的原文（`0` 时原文标签页、开头摘录、导出附带原文对访客都不可用） |
| `DEFAULT_VISIBILITY` | `public` | 未单独设置的记录对访客是否可见 |
| `GUEST_PDF_PER_HOUR` | `10` | 每个访客 IP 每小时可用服务端 PDF 的次数（排版要启动 Chromium，较耗资源）；超出后仍可用浏览器“打印 → 另存为 PDF”。`0` = 访客只用浏览器打印 |
| `SESSION_DAYS` | `14` | 登录有效期（天） |
| `LOGIN_MAX_FAILURES` / `LOGIN_LOCK_MINUTES` | `5` / `15` | 登录失败限流 |
| `SECRET_KEY` | 空 | Cookie 签名密钥；空 = 自动生成 `secret.key` |
| `COOKIE_SECURE` | `auto` | 按请求协议决定 Cookie 是否只走 HTTPS（Nginx 配置已传 `X-Forwarded-Proto`） |
| `TRUSTED_PROXIES` | `127.0.0.1,::1` | 受信任的反向代理地址；Nginx 不在本机时改成它的 IP |

> [!TIP]
> 前 4 项（`PUBLIC_ACCESS`、`PUBLIC_SOURCE_TEXT`、`DEFAULT_VISIBILITY`、`GUEST_PDF_PER_HOUR`）也可以在管理员的“⚙ 设置”页里改，立即生效，见下一节。

### 升级说明：从旧版本升级到访客分享版

按维护篇“升级到新版本”正常升级即可（`.env` 和记录都保留），但请注意以下**行为变化**：

1. **整站从“必须登录”变为“访客可浏览”**。旧版的浏览器弹窗登录（HTTP Basic）已取消，`APP_USER` / `APP_PASSWORD` 改为在页面里的“管理员登录”中使用，原账号密码不用改。
2. **旧记录默认对访客可见**（`DEFAULT_VISIBILITY=public`）。想先审一遍再公开：**升级前**在 `.env` 加 `DEFAULT_VISIBILITY=private`，登录后在资料库里批量“设为访客可见”；想维持旧版“全站私有”：加 `PUBLIC_ACCESS=0`。
3. **原文默认不对访客公开**（`PUBLIC_SOURCE_TEXT=0`）。
4. 旧版没设 `APP_PASSWORD` 时任何人都能剖析；现在**没有管理员时只有本机访问能剖析**。从外网管理请先设置管理员。
5. 数据目录里会新出现 `secret.key`（以及用命令行加过管理员后的 `users.json`），请和记录一起备份；删掉 `secret.key` 等于让所有人退出登录。
6. 首次启动自动把索引升级到 v4（加入可见性字段），无需操作。

---

## 网页设置：常用参数在线改、免重启

管理员登录后，点侧栏底部 **“⚙ 设置”**（或访问 `/#settings`）。改完点“保存”，**立即生效、不用重启服务**：对之后新开始的剖析生效，正在运行的不受影响。

### 能改什么、不能改什么

| 在网页上改（白名单） | 只能改 `.env` 并重启（设置页底部只读显示） |
|---|---|
| 默认服务商 `LLM_PROVIDER`、菜单中可选的服务商 `LLM_PROVIDERS` | API 密钥 `*_API_KEY`（只显示“已设置 / 未设置”，从不显示内容） |
| 各家默认模型 `*_MODEL`、候选模型 `*_MODELS` | 接口地址 `*_BASE_URL`、`OPENAI_API_MODE` |
| 推理强度 `OPENAI_REASONING_EFFORT` / `GEMINI_THINKING_LEVEL` / `OPENROUTER_REASONING_EFFORT` | CLI 路径 `*_CLI_PATH`、追加参数 `*_CLI_ARGS`、`CLI_WORKDIR`、`CLI_KEEP_API_KEYS` |
| `DEFAULT_MAX_ROUNDS`、`OUTPUT_LANGUAGE`、`STRICT_ORDERS` | `DATA_DIR`、`SECRET_KEY`、`APP_USER` / `APP_PASSWORD`（账号用 `python -m app.users`） |
| `MAX_DIRECT_CHARS`、`CHUNK_CHARS`、`MAX_OUTPUT_TOKENS`、`REASONING_MAX_OUTPUT_TOKENS` | `COOKIE_SECURE`、`TRUSTED_PROXIES`、`SESSION_DAYS`、登录限流 |
| `REQUEST_TIMEOUT`、`CLI_TIMEOUT`、`HEALTH_SLOW_SECONDS(_CLI)` | `MAX_UPLOAD_MB` / `MAX_IMPORT_MB`（要和 Nginx 的 `client_max_body_size` 一起改） |
| `PUBLIC_ACCESS`、`PUBLIC_SOURCE_TEXT`、`DEFAULT_VISIBILITY`、`GUEST_PDF_PER_HOUR`、`PDF_ENGINE` | `MAX_CONCURRENT_JOBS`（启动时确定，改了要重启） |

**为什么不把密钥、接口地址、CLI 路径也放进网页？** 效率上它们一次配好、很少变；安全上它们是“改错了会出事”的项：

- 密钥能在网页改，管理员登录（Cookie）一旦被盗，对方就能换成自己的密钥或设法套出你的密钥；
- 接口地址能在网页改，对方把它指向自己的服务器，你的密钥就会随每次请求发过去；
- CLI 路径 / 参数能在网页改，等于允许从浏览器在服务器上执行任意程序。

网页能改的都是“改错了只是效果不好”的参数，且逐项校验（数字有上下限、选项只能从列表里选、模型名不能以 `-` 开头以免被 CLI 当成参数）；一项不合法则整批不保存。

### 保存在哪里、和 .env 的关系

- 保存在数据目录的 `settings.json`（权限 600），**升级换代码包不会丢**；
- 网页上改过的项**优先于 `.env`**，标记为“网页”；没改过的显示“.env”或“默认”；
- 每个改过的项旁边有“恢复”，点一下即回到 `.env` / 默认值（从 `settings.json` 删除该项）；
- 想一次性全部撤销：删掉 `settings.json` 后重启服务；
- 每次保存会在服务日志里记一行 `[settings] 谁 修改了：…`（`sudo journalctl -u reflexive-reader | grep settings`）。

> [!NOTE]
> 服务商本身仍需先在服务器上配好（填密钥、安装并登录 CLI）。网页只决定“默认用哪个、菜单里列哪些、参数多少”；没配好的服务商在菜单里显示“（未就绪）”。

---

## 切换 / 更换模型

### 在网页上切换服务商与模型

左侧表单里有两个下拉菜单：**服务商**、**模型**。菜单里有哪些选项由 `.env` 决定（`LLM_PROVIDERS` 与 `*_MODELS` 也可以在“⚙ 设置”页里直接改，免重启）：

```ini
# 网页上可选的服务商（逗号分隔，第一个为默认）。留空 = 自动列出已填密钥的 API 服务商
LLM_PROVIDERS=gemini,openrouter,claude_cli

# 每家各自的配置照常填写（密钥 / CLI 登录）
GEMINI_API_KEY=AIzaSy……
OPENROUTER_API_KEY=sk-or-v1-……
CLAUDE_CLI_PATH=/home/rr/.local/bin/claude

# 可选：每家的候选模型（默认模型 *_MODEL 总在第一位）。留空 = 用内置的常见型号
GEMINI_MODELS=gemini-4-argon,gemini-4-carbon,gemini-3.8-flash
OPENROUTER_MODELS=anthropic/claude-sonnet-5.5,google/gemini-4-argon,openai/gpt-6.1-sol
CLAUDE_CLI_MODELS=default,opus,sonnet
```

规则：

| 情况 | 菜单表现 |
|---|---|
| `LLM_PROVIDERS` 留空 | 自动列出已填密钥的 `anthropic / openai / gemini / openrouter` |
| 命令行后端（`*_cli`，含 `gemini_api_cli`） | **不会自动出现**，必须写进 `LLM_PROVIDERS`（或设为 `LLM_PROVIDER`）——避免把个人订阅意外暴露给他人 |
| 某家未配置好（没密钥 / CLI 找不到） | 显示为灰色“（未就绪）”，不能选；表单下方给出原因 |
| `LLM_PROVIDER` 有值 | 它总排第一，作为默认选项 |
| 模型菜单最后一项“自定义…” | 临时输入任意模型名（只对当前选中的服务商有效） |
| OpenAI 兼容服务（改了 `OPENAI_BASE_URL`） | 只列出 `OPENAI_MODEL`，其它型号用 `OPENAI_MODELS` 或“自定义…” |

浏览器会记住你上次选的服务商和模型。每份报告的标题下方都会标注“服务商 · 模型”，资料库里也能按它筛选，方便对比不同模型的剖析质量。

改完 `.env` 重启，再自检全部服务商：

```bash
cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.check --all
```

### 更换默认服务商 / 模型

换默认服务商 / 模型、推理强度：在“⚙ 设置”页里改，立即生效；也可以改 `.env` 后**重启**（`sudo systemctl restart reflexive-reader`）。
**新填密钥、改接口地址、改 CLI 路径**只能改 `.env` 并重启，再跑一次自检确认。

| 想做的事 | 修改 |
|---|---|
| 从 Claude 换成 Gemini | `LLM_PROVIDER=gemini`，填 `GEMINI_API_KEY` |
| 从 Gemini 换成 OpenAI | `LLM_PROVIDER=openai`，填 `OPENAI_API_KEY` |
| 从 Gemini 直连换成 Gemini API CLI | 先装 `gemini-api`（5.5 节），再设 `LLM_PROVIDER=gemini_api_cli`、`GEMINI_API_CLI_PATH=/usr/local/bin/gemini-api`；`GEMINI_API_KEY` 不用动 |
| 换同一家的其它模型 | 改 `GEMINI_MODEL` / `OPENAI_MODEL` / `ANTHROPIC_MODEL` |
| 改用 OpenRouter | `LLM_PROVIDER=openrouter`，填 `OPENROUTER_API_KEY`；之后换厂商只改 `OPENROUTER_MODEL` |
| 改用 DeepSeek 等兼容服务 | `LLM_PROVIDER=openai`，改 `OPENAI_BASE_URL`、`OPENAI_MODEL`、`OPENAI_API_KEY` |
| 让模型想得更深 / 更快 | OpenAI：`OPENAI_REASONING_EFFORT=high`（或 `low`）；Gemini：`GEMINI_THINKING_LEVEL=HIGH`（或 `LOW`），对 `gemini` 直连和 `gemini_api_cli` 都生效 |
| 单次分析临时换服务商 / 模型 | 无需改配置：在网页表单的下拉菜单中选择（服务商需在 `LLM_PROVIDERS` 中且已配置好） |
| 让菜单里多几个模型 | 填 `GEMINI_MODELS` / `OPENAI_MODELS` / `OPENROUTER_MODELS` / `CLAUDE_CLI_MODELS` / `GEMINI_API_CLI_MODELS` 等（逗号分隔） |
| 后来想加用付费订阅 | 按第 5 步以 rr 安装并登录 CLI；服务用户不是 rr 的，在 `~/reflexive-reader` 里执行 `sudo SVC_USER=rr bash deploy/install_ubuntu.sh` 重装；再按 7.2 / 7.3 改 `.env` |

**各家可选模型参考**（名称以官方文档为准）：

| 服务商 | 推荐（默认） | 更强 | 更快更省 |
|---|---|---|---|
| Gemini | `gemini-4-argon` | `gemini-4-carbon` | `gemini-3.8-flash` |
| Gemini API CLI | 留空（CLI 默认，目前 `gemini-4-hydrogen`） | 型号与 Gemini 通用：`gemini-4-argon`、`gemini-4-carbon` | `gemini-3.8-flash` |
| OpenAI | `gpt-6.1-sol` | `gpt-6-astra` | `gpt-6-luna` |
| Claude | `claude-opus-5-5` | `claude-fable-5-1` | `claude-sonnet-5-5` / `claude-haiku-5-5` |
| OpenRouter | `anthropic/claude-sonnet-5.5` | `anthropic/claude-opus-5.5`、`openai/gpt-6-astra` | `google/gemini-3.8-flash`、`openai/gpt-6-luna` |

> OpenRouter 的模型名用**点号**（`claude-sonnet-5.5`），Anthropic 官方用**连字符**（`claude-sonnet-5-5`），不要混用。

> [!NOTE]
> **关于 OpenAI 的接口形态**：GPT-6 系列的工具调用只能走新版 **Responses API**，程序在使用官方地址时会自动采用它（`OPENAI_API_MODE=auto`）。第三方兼容服务一般只支持经典的 Chat Completions，程序会自动切换。极少数情况下自动判断不对，可手动设 `OPENAI_API_MODE=responses` 或 `chat`。

---

## 资料库：分类、筛选、搜索、批量整理

记录多了以后，侧栏只显示**最近 10 条**（可快速切换“最近 / ★ 收藏 / 进行中”，并即时搜索）；完整管理在**资料库**页：点侧栏“资料库 →”，或访问地址 `/#library`。

### 分类是怎么来的：两层

| 层 | 来源 | 内容 |
|---|---|---|
| **自动分面** | 零阶“体裁”识别 + 文件信息，无需手工 | 体裁（书籍/论文/评论…）、学科、格式（EPUB/PDF/DOCX/Markdown/HTML/网址/粘贴…）、主导阶次（一阶·证明…）、领域、Adler 大类、服务商·模型、状态、月份、**原文缺席的阶次**（找出“没有三阶”的文本等） |
| **个人整理** | 你自己在报告页“整理”里设置 | **书架**（用 `/` 分级，如 `城市规划/交通`，在资料库里呈树状）、**标签**（逗号分隔，会根据零阶给出建议标签）、**收藏 ★**、**备注**、自定义**显示标题** |

左侧每个分面都带计数；勾选多个值 = “或”，跨分面 = “且”。计数会随其它条件实时变化，选到 0 条的值会变灰。

### 搜索语法

| 写法 | 含义 |
|---|---|
| `诱发需求` | 在标题、作者、主旨、关键词、标签、书架、备注等中全文查找 |
| `作者:阿德勒` `标签:拥堵` `书架:哲学` `格式:epub` `体裁:论文` `领域:交通` `模型:gemini` `备注:待核查` | 只在指定字段里找 |
| `-示例` | 排除包含“示例”的记录 |
| `"系统 动力学"` | 引号包住的短语 |

多个条件用空格分隔，全部满足才显示。在侧栏搜索框里按 **回车** 会把搜索带到资料库；在资料库页按 **`/`** 直接聚焦搜索框。

### 排序、分组、批量

- 排序：最近创建 / 最近更新 / 标题 / 作者 / 篇幅。
- 分组：按书架 / 体裁 / 格式 / 主导阶次 / 月份 / **原文（多模型同组）** 分组显示。按原文分组时，每组标题旁有“⇆ 对比这 N 个模型”。
- 列表中同一原文被多个模型剖析过的记录带 `⇆ N 个模型` 标记；失败的记录带失败类型标签（如“服务过载 · 503”，含义见“模型状态检测”）。
- 勾选记录（或“全选结果”）后出现批量栏：收藏、取消收藏、移到书架、加标签、去标签、**⇆ 对比所选**、导出所选（ZIP）、设为访客可见 / 仅管理员可见、删除。
- 筛选、排序、分组的选择会被浏览器记住。

> 内置示例是只读的：不能整理或删除。想在示例上做笔记，可在导入时选“另存为副本”。

导入、备份见维护篇“备份与导入”。

---

## 模型状态检测

### 在哪里看

- 左侧表单“模型”下拉菜单下方有一行**状态标签**，显示所选模型最近一次检测的结果和时间，旁边的“检测”只测这一个模型。
- 点“全部模型 →”打开**模型状态面板**：列出菜单里每个服务商的每个候选模型，可逐个检测，也可“检测全部”
  （API 模型 3 个一批并发；同一命令行后端的模型逐个串行——订阅 CLI 是为了不挤占订阅额度，`gemini_api_cli` 也按同样方式排队）。
- 面板底部是全部标签的图例和判定规则；检测结果保存在数据目录的 `health.json`，重启后仍在。

> [!WARNING]
> 检测会**真实调用一次模型**（极小的结构化输出任务，不重试），会消耗少量额度 / 订阅用量，所以**从不自动运行**，只在你点击时才测。
> “未配置”不需要调用：没填密钥、CLI 找不到时直接判定。

### 标签一览（不重不漏）

每次检测**必定落在、且只落在**下表一个标签上：

| 分组 | 标签 | 含义 | 典型来源 | 怎么办 |
|---|---|---|---|---|
| 可用 | **正常** | 结构化输出一次成功 | — | — |
| 可用 | **降级可用** | 能用，但走了 JSON 降级 / 修复重试，或耗时超过阈值 | 慢于 `HEALTH_SLOW_SECONDS`（默认 30 秒，CLI 120 秒） | 可以用；长文档可能更慢或更易出错 |
| 配置 | **未配置** | 服务端没有这家的密钥 / CLI | 密钥为空、CLI 不在 PATH | 填 `.env` 后重启 |
| 配置 | **认证失败** | 密钥无效或 CLI 未登录 | 401、`invalid api key`、`Not logged in` | 重新复制密钥 / 重新登录 CLI |
| 配置 | **无权限** | 认证通过但不允许使用 | 403、地区不支持（Gemini 是 `400 … User location is not supported`，agy 是 `not available in your location`）、模型未开通 | 见“常见问题”各服务商的 403；Google 的地区规则见 1.8 |
| 配置 | **模型不存在** | 模型名错误或已下线 | 404、`model not found` | 改 `*_MODEL` / `*_MODELS` |
| 请求 | **输入超限** | 请求体或上下文太长 | 413、`context length` | 调小 `MAX_DIRECT_CHARS` / `CHUNK_CHARS` |
| 请求 | **请求被拒** | 其他参数错误 | 其余 4xx（参数不支持等） | 换模型或查看详情里的原始报错 |
| 账户 | **额度耗尽** | 余额 / 订阅用量用完 | 402、`insufficient_quota`、`usage limit` | 充值，或等订阅额度重置 |
| 账户 | **限流** | 短时间请求太多 | 429（每分钟限额） | 稍等再试；减少并发 `MAX_CONCURRENT_JOBS` |
| 服务 | **服务过载** | 服务方临时满载 | 503、529、`overloaded` | 稍后再试，或换模型 / 服务商 |
| 服务 | **服务端错误** | 服务方内部错误 | 500、502 等其余 5xx | 稍后再试 |
| 网络 | **超时** | 等不到回复 | 客户端超时、408、504、524 | 检查网络；CLI 调大 `CLI_TIMEOUT` |
| 网络 | **网络不通** | 连不上接口 | DNS、代理、TLS、拒绝连接 | 检查防火墙 / `HTTPS_PROXY` |
| 输出 | **内容拦截** | 被安全策略拒绝 | `blockReason`、`content_filter` | 换文本或服务商 |
| 输出 | **输出不合法** | 回了内容但不能用 | 空输出、被截断、不是 JSON | 调大输出额度，或换更强的模型 |
| 其他 | **未知错误** | 以上都不命中 | — | 看详情里的原始报错 |

另有两个界面状态不算检测结果：**未检测**（从没测过）和**检测中**。

**判定顺序（先命中者为准，保证不会同时属于两类）：**
① 程序已确知的错误类型（如超时、CLI 未登录、内容拦截）→ ② 状态码 + 关键词的特例（如 `429 + insufficient_quota` 是“额度耗尽”而非“限流”，`400 + context length` 是“输入超限”）→
③ 纯状态码 → ④ 只有文字时按关键词 → ⑤ 未知错误。

剖析任务中途失败时，进度区、报告页和资料库也用**同一套标签**显示失败原因。

---

## 多模型对比

### 怎么做

三种入口，结果一样：

1. **新上传时**：表单里展开“＋ 同时用其他模型剖析（对比）”，勾选若干模型，与主模型一起提交。提交后自动进入对比视图。
2. **已有记录**：报告页顶部“用其他模型重新剖析”，选模型即可（复用原文库里的原文，不用重新上传；记录缺原文时会先请你补全，见维护篇“备份与导入”）。
3. **事后挑选**：资料库里勾选几条记录 →“⇆ 对比所选”；或按“原文（多模型同组）”分组后点组标题旁的“⇆ 对比这 N 个模型”。

对比视图（地址形如 `#compare/<原文指纹>`）包含：模型卡片（状态、耗时、令牌 / 费用、反身轮数）、**一致与分歧**、阶次结构判定、
五阶“在场 / 强度”矩阵、各阶要点并排、综合摘要并排。仍在运行的任务每 3 秒自动刷新；失败的模型显示失败标签，对应阶次写“任务中断，本阶未生成”。

> 多个任务会排队执行：同时运行数由 `MAX_CONCURRENT_JOBS`（默认 2）控制；同一个订阅 CLI 的任务始终一个接一个跑。

### 为什么是“并排对比”而不是“版本迭代”

- 不同模型对同一原文的剖析是**相互独立的平行观察**：没有先后，也没有谁修订谁。用 v1 → v2 → v3 表达会伪造出一条并不存在的进化线。
- “版本”在本程序里专指**同一次剖析内部**由第四阶反身审计回写形成的修订（时间轴），报告页各阶的“历史版本”就是它。两个概念分开，才不会混淆。
- 并排时最有价值的信息才看得见：**多个模型都同意的判断更可靠；出现分歧的地方，正是需要回到原文核对的地方。**

每个模型生成一条独立记录，按**原文指纹**（规范化全文的 SHA-256 前 16 位，忽略空白差异）自动归组，所以不用手动关联。

---

## 严格分阶

零阶会为一至四阶分别给出**原文在场判定**——**显性**（原文明确在做）/ **隐性**（有迹象但没展开）/ **缺席**（原文没有），
附判定依据与原文引文，并给出一句“阶次结构判定”（如“一阶为主；二阶隐性；三阶缺席”）。

开启严格分阶时（默认开启；表单里“严格分阶”复选框可逐次切换）：

- 判为**缺席**的一至三阶**不调用模型**，报告中显示“○ 原文缺席”卡片与依据，不会为了五阶齐全而强行编出内容；
- **第四阶总会运行**（它审计的是分析本身）。若它在原文中找到可定位的依据，会**推翻缺席判定**并补做该阶，报告中显示“⟲ 推翻缺席判定”；
- 每阶的输出分成两层：原文本身的内容，与分析者超出原文的重建 / 建议（单列为灰底的“分析者扩展 · 非原文”）。

```ini
# .env（也可在“⚙ 设置”里改）：1 = 默认开启（推荐）；0 = 默认关闭，每阶都分析（想看“补位式”解读时）
STRICT_ORDERS=1
```

> 不同意某阶的“缺席”判定？取消勾选“严格分阶”后用“用其他模型重新剖析”再做一次，或用另一个模型对比看看是否一致。

---

## 导出 HTML / PDF

### 导出什么

报告页顶部“导出 HTML”“导出 PDF”，点击后可勾选附加内容：

| 选项 | 说明 |
|---|---|
| 附带原文 | 文末附全文（默认在 5 万字以内时勾选）；HTML 的数据块同时带上原文，导入后可重新剖析（访客在 `PUBLIC_SOURCE_TEXT=0` 时不可用） |
| 各阶的历史版本 | 反身修订前的各版（没有修订时为灰色） |
| 反身迭代时间线 | 每轮审计的发现与回写 |
| 运行日志 | 调用过程记录（仅管理员） |

两种格式内容一致：元信息（服务商、模型、用时、令牌、原文指纹）、目录、零阶到四阶全部内容（含在场判定、缺席卡片、分析者扩展）、
**已渲染的因果回路图**（内联 SVG，离线可看）、综合摘要。

- **HTML**：单文件，不依赖网络，任何浏览器打开；文末内嵌数据块，可在资料库“导入…”还原。
- **PDF**：A4 排版，页眉标题、页脚页码、书签目录，用于阅读和归档（不能导入）。

### 让服务端生成 PDF（推荐，可选）

服务端用无头 Chromium 排版，字体与分页最稳定。没装时网页会**自动改用浏览器的“打印 → 另存为 PDF”**（弹出打印对话框，目标选“另存为 PDF”即可），内容相同。

**服务器**：安装脚本默认已安装（`WITH_PDF=1`），Chromium 在 `/opt/reflexive-reader/.playwright`，service 文件里的
`PLAYWRIGHT_BROWSERS_PATH` 已指向它。装失败或当初用了 `WITH_PDF=0`，补装（👤 rr）：

```bash
sudo apt install -y fonts-noto-cjk
cd /opt/reflexive-reader
sudo -u reflexive .venv/bin/python -m pip install -r requirements-pdf.txt     # 订阅 CLI 模式去掉 sudo -u reflexive
sudo PLAYWRIGHT_BROWSERS_PATH=/opt/reflexive-reader/.playwright .venv/bin/python -m playwright install --with-deps chromium
sudo chown -R reflexive: /opt/reflexive-reader/.playwright       # 订阅 CLI 模式下改成 rr:
sudo systemctl restart reflexive-reader
```

或者更省事：在 `~/reflexive-reader` 里重新执行一次安装脚本（`sudo bash deploy/install_ubuntu.sh`，默认 `WITH_PDF=1`）。
本机试用的补装命令见附录 A。

> 想始终用浏览器打印（例如服务器内存很小）：`.env` 里设 `PDF_ENGINE=browser`（也可在“⚙ 设置”里改）。
> 服务端排版时页面脚本被禁用、外部网络被拦截，导出的只是报告本身。

---

# 维护篇

## 数据存放在哪里

**代码与数据完全分离：** 代码在 `/opt/reflexive-reader`（安装源在 `~/reflexive-reader`），记录、原文库、账号、设置都在数据目录里，安装脚本不会碰它。

| 运行方式 | 数据目录 | 说明 |
|---|---|---|
| 服务器（一键脚本） | `/var/lib/reflexive-reader` | 服务与命令行工具共用 |
| 本机试用（`./run.sh`，附录 A） | `~/.local/share/reflexive-reader` | 启动时终端会打印路径 |
| 自定义 | `.env` 中 `DATA_DIR=/你想要的路径` | 例如放到数据盘 `/data/rr` |

目录内容：

```
/var/lib/reflexive-reader/
├── jobs/<记录ID>.json            完整报告，每条一个文件
├── jobs/<记录ID>.txt             旧版本逐条保存的原文（仍可读取，不必迁移）
├── sources/<原文指纹>.txt        原文库（T9.2 起）：同一份原文只存一份，多模型剖析共用；没有记录再用时自动删除
├── index.json                    摘要索引，可随时删除，会自动重建
├── users.json                    命令行添加的管理员（scrypt 哈希）
├── secret.key                    登录 Cookie 签名密钥（自动生成；删掉 = 所有人退出登录）
├── settings.json                 “⚙ 设置”页保存的参数
└── health.json                   模型状态检测结果
```

网页“资料库”页底部会显示当前数据目录；“⚙ 设置”页底部还会显示原文库的份数与大小。
需要备份的只有两样：**数据目录**（定期）和 **`/opt/reflexive-reader/.env`**（改过就备份一次）。

## 备份与导入

**网页操作**（管理员，资料库页右上角）：

- **备份全部（ZIP）**：下载所有记录（含原文）。建议定期做一次。
- **导入…**：可多选文件，支持：

| 文件 | 来源 | 能还原 |
|---|---|---|
| `*.json` | 报告页“导出 JSON”（含原文） | ✓ |
| `*.zip` | “备份全部 / 导出所选”；或把旧版本 `data/jobs` 目录打成的 ZIP | ✓ |
| `*.md` | **新版**报告页“导出 Markdown”（文末内嵌数据块；**T9.2 起管理员导出时附带压缩的原文**，访客导出不含） | ✓（含原文的导入后可直接重新剖析） |
| `*.html` / `*.htm` | 报告页“导出 HTML”（文末内嵌数据块；勾选“附带原文”时连原文一起） | ✓（带原文的导入后还能重新剖析 / 做多模型对比） |
| `*.md` | **旧版**导出的 Markdown | ✗ 只有可读文字、没有结构化数据，无法还原；请改用旧目录 `data/jobs` 导入 |

导入时选择遇到同一条记录怎么办：**跳过**（默认）/ **覆盖** / **另存为副本**（标题后加“（副本）”）。
选“跳过”时，如果库里那条记录**缺原文**而导入的文件**带原文**（例如先导入了旧的 Markdown，再导入同一条的 JSON），会自动为它补全原文；
导入结果会显示“为 N 条已有记录补全了原文”和“其中 N 条没有原文”。

**缺原文的记录怎么重新剖析？** 报告页点“用其他模型重新剖析”，会先弹出“补全原文”：上传当初的原文件或粘贴原文即可。
程序会核对原文指纹，内容和当初剖析的不一致时会提醒你确认（确认后该记录改按新原文归组）。补全的原文存入原文库，同一原文的其它记录也随之可用。

**命令行**（适合大量记录、或在服务器上操作；👤 rr）：

```bash
cd /opt/reflexive-reader
sudo -u reflexive .venv/bin/python -m app.library info                                  # 数据目录与记录数
sudo -u reflexive .venv/bin/python -m app.library export /tmp/rr-backup-$(date +%F).zip # 备份全部
sudo -u reflexive .venv/bin/python -m app.library import /tmp/rr-backup.zip             # 导入备份
sudo -u reflexive .venv/bin/python -m app.library import /旧程序目录/data/jobs           # 导入旧版本目录（会配对原文 .txt）
sudo -u reflexive .venv/bin/python -m app.library import a.json b.md c.zip --overwrite  # 多个文件；--copy 另存为副本
```

> [!TIP]
> - 服务用户 `reflexive` 读不到 rr 家目录里的文件，导入 / 导出请用 `/tmp` 中转（例如 `cp ~/备份.zip /tmp/`），导出后 `cp /tmp/rr-backup-*.zip ~/` 再下载。
> - 💻 下载到自己电脑：`scp rr@1.2.3.4:~/rr-backup-*.zip .`（或用 WinSCP / Cyberduck）。
> - 网页导入单次上限默认 1024 MB（`.env` 的 `MAX_IMPORT_MB`）；随包的 Nginx 配置 `client_max_body_size 1024m` 已同步调大。更大的备份请用命令行导入。

## 升级到新版本

**升级只换代码包。** 资料再多也不用随代码包传来传去——代码包里只有源码；`.env` 由安装脚本自动保留，数据目录不受影响。

**服务器（一键脚本安装的）：**

```bash
# 💻 自己电脑：上传新代码包（同第 4 步）
scp reflexive-reader.zip root@1.2.3.4:/home/rr/

# 👤 rr（登录服务器后 su - rr）
cd ~
mv reflexive-reader reflexive-reader.old-$(date +%F)   # 旧的解压目录只是安装源，挪开即可（数据不在这里）
unzip reflexive-reader.zip
cd reflexive-reader
sudo bash deploy/install_ubuntu.sh                     # 自动沿用原来的服务用户（订阅 CLI 模式仍是 rr）与 HTTPS 配置
cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.check   # 订阅 CLI 模式去掉 sudo -u reflexive
```

> [!NOTE]
> - 脚本会打印“沿用现有服务的运行用户：…”。想换运行用户时才需要显式写 `SVC_USER=…`。
> - 新版本 `.env.example` 可能新增了配置项，都有默认值，**不改也能用**。想看有哪些：`sudo diff /opt/reflexive-reader/.env /opt/reflexive-reader/.env.example`。
> - 确认新版本正常后，`rm -rf ~/reflexive-reader.old-*` 删除旧安装源。
> - 本机试用（`./run.sh`）的升级方法见附录 A。

**各版本升级时自动发生 / 需要留意的事：**

| 升级到 | 说明 |
|---|---|
| 资料库版（数据目录分离） | 首次启动会把**当前程序目录**下 `data/jobs/` 里的旧记录**复制**（不是移动）到新的数据目录，资料库顶部会提示迁移了几条；每个旧目录只迁移一次。安装脚本会保留 `/opt/reflexive-reader/data/`，所以服务器上**无需任何操作** |
| 对比与导出版 | 索引升级到 v3，为每条记录补算**原文指纹**（同一原文的多次剖析自动归组）；旧记录照常打开，只是没有零阶“在场判定”徽章，想要的话用“用其他模型重新剖析”重做一次；`.env` 新增项都有默认值 |
| 访客分享版（T9） | **访问方式改变**：默认任何人可以免登录浏览旧记录。不想公开请**升级前**在 `.env` 加 `DEFAULT_VISIBILITY=private` 或 `PUBLIC_ACCESS=0`，详见使用篇“访问权限 · 升级说明” |
| T9.2（原文库、网页设置） | 无需操作。旧记录的原文（`jobs/<ID>.txt`）原地保留、照常使用；之后新增的原文写入 `sources/`。**回退**到 T9.2 之前的版本时，新建记录的原文在 `sources/` 里旧版本读不到（报告本身不受影响，只是不能“重新剖析”）——回退前先“备份全部（ZIP）” |
| T9.3 | 程序无变化；安装脚本升级时**自动沿用原服务用户**，并**保留 certbot 的 HTTPS 配置**（以前忘写 `SVC_USER=` 会把订阅 CLI 模式的服务改回 `reflexive`） |
| Gemini API CLI 版（本版） | 无需操作，原有配置照常使用。新增服务商 `gemini_api_cli`（Google 官方 `gemini-api`，用 `GEMINI_API_KEY` 按量计费）：想用时按 5.5 节安装、7.1 配置；不用的话什么都不用改。地区报错（`User location is not supported` / `not available in your location`）现在统一归为“无权限”并给出说明 |

> 旧版 `.env` 只有 `ANTHROPIC_API_KEY` 的，新版仍可直接使用（会自动识别为 Claude）。

## 换服务器 / 整机迁移

新服务器先按第 2 ~ 9 步装好程序，再二选一：

```bash
# ① 只迁移记录与原文：旧服务器网页“资料库 → 备份全部（ZIP）”，新服务器“导入…”；或命令行
cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.library export /tmp/rr-backup.zip

# ② 连账号、设置、登录密钥一起迁移：打包整个数据目录（先停服务，保证一致）
#    旧服务器：
sudo systemctl stop reflexive-reader
sudo tar czf ~/rr-data-$(date +%F).tgz -C /var/lib reflexive-reader
sudo systemctl start reflexive-reader
#    把 tgz 传到新服务器的 /home/rr/ 后，在新服务器：
sudo systemctl stop reflexive-reader
sudo tar xzf ~/rr-data-*.tgz -C /var/lib && sudo chown -R reflexive:reflexive /var/lib/reflexive-reader   # 订阅 CLI 模式改成 rr:rr
sudo systemctl start reflexive-reader
```

别忘了把旧服务器的 `/opt/reflexive-reader/.env` 也带过去（或在新服务器重新填）。

## 日常运维速查

| 操作 | 命令（👤 rr） |
|---|---|
| 查看状态 | `sudo systemctl status reflexive-reader` |
| 重启（改了 .env 之后） | `sudo systemctl restart reflexive-reader` |
| 停止 / 启动 | `sudo systemctl stop reflexive-reader` / `start` |
| 实时日志 | `sudo journalctl -u reflexive-reader -f`（`Ctrl + C` 退出） |
| 最近 100 行日志 | `sudo journalctl -u reflexive-reader -n 100 --no-pager` |
| 编辑配置 | `sudo nano /opt/reflexive-reader/.env`，改完重启 |
| 备份全部记录 | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.library export /tmp/rr-backup-$(date +%F).zip`（或网页“资料库 → 备份全部”） |
| 备份配置 | `sudo cp /opt/reflexive-reader/.env ~/rr-env-$(date +%F).bak`（网页设置在数据目录的 `settings.json`，随数据目录备份） |
| 整个数据目录打包 | `sudo systemctl stop reflexive-reader && sudo tar czf ~/rr-data-$(date +%F).tgz -C /var/lib reflexive-reader && sudo systemctl start reflexive-reader` |
| 导入记录 | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.library import /tmp/备份.zip` |
| 自检（菜单里全部服务商） | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.check --all` |
| 升级 / 更换 gemini-api 版本 | 把 5.5 节的安装命令换个 `GEMINI_VERSION=` 再执行一次（去掉它 = 装最新版），然后跑一遍自检；不用重启服务 |
| 模型状态（各模型是否可用） | 网页“全部模型 →”→“检测全部”（会消耗少量额度）；结果在 `/var/lib/reflexive-reader/health.json` |
| 新增 / 改密码 / 删除管理员 | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.users add 名字`（`passwd` / `del` / `list`；立即生效） |
| 让所有人退出登录 | `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.users logout-all` |
| PDF 导出是否为服务端排版 | 看自检输出末尾的 `[PDF 导出]` 行，或浏览器访问 `/api/export/pdf/status` |
| 更新系统 | `sudo apt update && sudo apt upgrade -y`（偶尔做一次；提示需要重启时 `sudo reboot`，服务会自动启动） |
| 证书续期 | certbot 已自动续期；检查：`sudo certbot renew --dry-run` |

> 订阅 CLI 模式：表中的 `sudo -u reflexive` 全部去掉；数据目录归 `rr` 所有。

**改参数**：默认模型、候选模型、轮数、访客权限等在网页“⚙ 设置”里改即可，免重启；密钥 / 接口地址 / CLI 路径改 `.env` 后重启。

**费用参考**：一次完整分析约 7~15 次模型调用（视反身迭代轮数而定）。原文放在请求的固定前缀中，Claude 显式缓存、OpenAI / Gemini / DeepSeek 自动缓存，重复读取部分按缓存价计费。可把“反身轮数”调到 1~2 降低成本。

> [!WARNING]
> 不要给 uvicorn 加 `--workers 2` 之类的多进程参数：任务进度保存在进程内存里，多进程会导致页面看不到进度。

---

## 常见问题

### 部署过程

| 现象 | 原因与解决 |
|---|---|
| `Could not get lock /var/lib/dpkg/lock-frontend` | 新服务器在后台自动更新，等 3~5 分钟再执行；不要删锁文件 |
| `unzip: command not found` | 第 2 步的 `apt install -y unzip curl ca-certificates nano` 没做 |
| `rr is not in the sudoers file` | 忘了 `usermod -aG sudo rr`：`exit` 回 root 执行它，再 `su - rr` 重新进入 |
| `sudo: unable to resolve host …` | 只是警告不影响使用；想消除：`echo "127.0.1.1 $(hostname)" \| sudo tee -a /etc/hosts` |
| `scp: … Permission denied` | 上传到 `/home/rr/` 要用 root（`root@1.2.3.4`），或用 rr 上传到 `rr@1.2.3.4:~/` |
| 启用 ufw 后 SSH 连不上了 | 没先放行 SSH：用云控制台的网页终端登录，执行 `ufw allow OpenSSH`（或 `ufw disable`） |
| `请用 sudo 运行` | 安装脚本要 `sudo bash deploy/install_ubuntu.sh`，不要直接 `bash …` 或 `./…` |
| `创建虚拟环境失败` / `ensurepip is not available` | 没装 venv 模块：`sudo apt install -y python3-venv` 后重跑安装脚本 |
| `pip install` 很慢或超时（国内服务器） | 换镜像后重跑安装脚本：`sudo mkdir -p /etc/pip && printf '[global]\nindex-url = https://pypi.tuna.tsinghua.edu.cn/simple\n' \| sudo tee /etc/pip.conf` |
| `playwright install` 失败 / 下载很慢 | 网络访问不到下载源：可设 `PLAYWRIGHT_DOWNLOAD_HOST` 为可用镜像后重试；实在不行用 `WITH_PDF=0` 安装，导出时用浏览器打印 |
| 安装完 `systemctl status` 显示 `failed` | 看日志：`sudo journalctl -u reflexive-reader -n 50 --no-pager`，最后几行就是原因 |
| `nginx -t` 报错 | 多半是手动改坏了配置：重跑 `sudo WITH_NGINX=1 bash deploy/install_ubuntu.sh` 恢复默认配置 |
| certbot 提示 `Could not automatically find a matching server block` | 安装时没写 `DOMAIN=`：按第 11 步先用 `DOMAIN=example.com` 重跑安装脚本，再执行 certbot |
| certbot 提示域名验证失败 | A 记录还没生效（`ping example.com` 不是你的 IP），或安全组没放行 80 |

### 通用

| 现象 | 原因与解决 |
|---|---|
| 自检 `[3/4] ✗ 服务端未配置 XXX_API_KEY` | `LLM_PROVIDER` 选的那家没填密钥；或者密钥填到了别家的变量里 |
| 自检 `LLM_PROVIDER=xxx 无效` | 只能写 `gemini` / `openai` / `anthropic` / `openrouter` / `claude_cli` / `codex_cli` / `agy_cli` / `gemini_cli` / `gemini_api_cli` / `fake`（也接受 `google`、`chatgpt`、`claude`、`claude-code`、`codex`、`agy`、`gemini-api`） |
| 自检 `网络错误` | 服务器连不上接口地址。地区不受支持见第 0 步的提示；需走代理的，在 `.env` 加 `HTTPS_PROXY=http://代理地址:端口` |
| “开始五阶剖析”按钮是灰的 | 页面上会显示具体原因（通常是密钥为空），改完 `.env` 记得重启服务 |
| 分析中途报“未返回内容 / 思考耗尽了输出额度” | 推理型模型把输出额度用在了“思考”上：调大 `REASONING_MAX_OUTPUT_TOKENS`（如 `48000`），或调低思考强度 |
| 报“JSON 无法解析（可能被截断）” | 输出太长被截断：调大 `MAX_OUTPUT_TOKENS`（兼容接口）/ `REASONING_MAX_OUTPUT_TOKENS`；或换更强的模型 |
| 报“上下文超长 / context length” | 模型窗口不够：调小 `MAX_DIRECT_CHARS`（如 `60000`）和 `CHUNK_CHARS`（如 `30000`） |
| 浏览器打不开网页 | ① `sudo systemctl status reflexive-reader` 看服务是否在跑；② 云安全组是否放行 80/443；③ `sudo ufw status`；④ `sudo nginx -t` |
| `address already in use` | 8000 端口被占用：修改 service 文件中的 `--port`，同时改 Nginx 的 `proxy_pass`；本机试用则 `PORT=9000 ./run.sh` |
| 上传大文件报 `413` | Nginx 限制：调大配置里的 `client_max_body_size`，并相应调整 `.env` 中的 `MAX_UPLOAD_MB` |
| 导入备份报 `413` / “超过上限” | 调大 `.env` 的 `MAX_IMPORT_MB` 和 Nginx 的 `client_max_body_size`（默认都是 1024），或改用命令行 `python -m app.library import` |
| 升级后看不到以前的记录 | 服务器：确认 `/opt/reflexive-reader/data/jobs` 还在，重启服务会自动迁移；本机试用：用 `python -m app.library import 旧目录/data/jobs` 导入；也可从“备份全部”的 ZIP 导入 |
| 导入 Markdown 提示“没有内嵌数据块” | 那是旧版本导出的 Markdown，只能阅读不能还原；改用 JSON / ZIP，或旧目录 `data/jobs` |
| 服务商菜单里某项是灰色“（未就绪）” | 该服务商未配置好（没填密钥 / CLI 找不到或未登录）；表单下方有原因，`python -m app.check --all` 可逐个诊断 |
| 菜单里没有我的订阅 CLI / `gemini_api_cli` | `*_cli` 不会自动出现，要写进 `LLM_PROVIDERS`（如 `LLM_PROVIDERS=claude_cli,gemini`，改 `.env` 需重启；也可在“⚙ 设置”里改，免重启） |
| 提交时报“服务商 xxx 未在服务端启用” | 浏览器记住了已从 `LLM_PROVIDERS`（或“⚙ 设置”里的“菜单中可选的服务商”）中移除的服务商：刷新页面重新选择即可 |
| PDF 提示“没有可提取的文字” | 扫描版 PDF，需要先 OCR（例如 `sudo apt install ocrmypdf` 后执行 `ocrmypdf 输入.pdf 输出.pdf`） |
| 重启后任务显示“服务重启时任务中断” | 正在进行的分析不会跨进程恢复，重新提交即可；已完成的报告不受影响 |
| 因果回路图不显示 | 图表库已随包附带（`static/vendor/mermaid.min.js`），确认该文件存在且浏览器没有拦截脚本 |
| 模型状态显示“限流”/“服务过载” | 429 / 503 / 529 是服务方的临时状态，不是配置错误：稍后重测，或在菜单里换模型；频繁限流就调小 `MAX_CONCURRENT_JOBS` |
| 模型状态一直是“未检测” | 检测从不自动运行（会花额度），点“检测”或“全部模型 → 检测全部” |
| 导出 PDF 时弹出了打印对话框 | 服务端 PDF 组件没装（或 `PDF_ENGINE=browser`），这是自动降级：目标选“另存为 PDF”即可；想要服务端排版见使用篇“导出 HTML / PDF” |
| PDF 里中文是方框 | 服务器缺中文字体：`sudo apt install -y fonts-noto-cjk`，然后重启服务 |
| 自检 `[PDF 导出]` 提示找不到 Chromium | 确认 `/opt/reflexive-reader/.playwright` 存在且属于服务用户；本机试用确认是同一个用户安装的 |
| 对比视图里缺了某个模型 | 只有原文指纹相同的记录才归为一组。旧版 Markdown 导入的记录不含原文，无法计算全文指纹，也无法“重新剖析”；改用带原文的 JSON / HTML 导入 |
| “用其他模型重新剖析”提示没有原文 / 弹出“先补全这条记录的原文” | 该记录是从不含原文的文件导入的（旧版 Markdown、访客导出的 JSON / HTML、未勾选“附带原文”的 HTML）。在弹窗里上传原文件或粘贴原文即可；或导入同一条记录带原文的 JSON / ZIP（选“跳过”也会自动补全） |
| 导入了 JSON 却还是没有原文 | ① 那份 JSON 是**未登录时（访客）**导出的，`PUBLIC_SOURCE_TEXT=0` 时不含原文——请登录管理员后重新导出；② T9.2 之前的版本在“跳过”模式下会丢弃已存在记录的原文，升级后重新导入一次即可 |
| 补全原文提示“与这条记录当初剖析的原文不一致” | 上传的文件和当初的不是同一份（或版本不同）。确认无误可继续，记录会改按新原文归组；否则找回当初的文件 |
| 在“⚙ 设置”里改了却没生效 | ① 正在运行的剖析用的是开始时的参数，新开始的才生效；② `MAX_CONCURRENT_JOBS`、密钥、接口地址、CLI 路径不在网页设置里，需改 `.env` 并重启；③ 浏览器记住了上次选的模型：在表单里重新选一下 |
| `.env` 改了但网页显示的还是旧值 | 该项在“⚙ 设置”里改过（标记“网页”），网页设置优先：点该项的“恢复”，或删掉数据目录的 `settings.json` 后重启 |
| 看不到“⚙ 设置” | 只有管理员可见：先登录 |
| 旧记录没有“显性 / 隐性 / 缺席”徽章 | 旧版本没有这项判定，属正常；需要时重新剖析一次 |
| 不同意某阶被判为“缺席” | 取消勾选“严格分阶”重新剖析，或换个模型对比；第四阶找到原文依据时也会自动推翻缺席判定 |

### 访问权限（访客 / 管理员）

| 现象 | 原因与解决 |
|---|---|
| 看不到上传表单、“开始五阶剖析”按钮 | 你是访客。点侧栏底部“管理员登录”；没有这个链接说明服务器还没设置任何管理员（第 9 步） |
| 忘记管理员密码 | 在服务器上执行 `cd /opt/reflexive-reader && sudo -u reflexive .venv/bin/python -m app.users passwd 名字`；`.env` 里的账号直接改 `APP_PASSWORD` 后重启服务 |
| 提示“登录失败次数过多，请 N 分钟后再试” | 同一 IP 失败太多被暂停，等待提示的时间即可；或重启服务立即清零（限流计数在内存中） |
| 登录后马上又变回访客 | ① 刚改过密码 / 执行过 `logout-all`，重新登录即可；② 用 HTTP 访问却设了 `COOKIE_SECURE=1`，改回 `auto` 或上 HTTPS |
| 提示“拒绝跨站提交” | 请求的来源域名与地址栏不一致：通常是 Nginx 没传 `Host $host`（用随包的配置即可），或从别的网站 / 书签脚本提交。直接在本站页面操作 |
| 所有访客都显示为同一个 IP / 被一起限流 | Nginx 不在本机：把 Nginx 的 IP 加进 `TRUSTED_PROXIES`；或 Nginx 配置里缺 `X-Real-IP` |
| 没设置管理员，从外网打开也想上传 | 设置管理员（第 9 步）；或用 SSH 隧道（第 11 步末尾）从本机访问 |
| 访客导出 PDF 提示“每小时最多…” | 访客服务端 PDF 限流（`GUEST_PDF_PER_HOUR`）。可改用浏览器“打印 → 另存为 PDF”，内容相同 |
| 访客看不到“原文”、导出里没有原文 | `PUBLIC_SOURCE_TEXT=0`（默认）。确实想公开就改为 `1`（“⚙ 设置”里改免重启） |
| 某条记录访客打开显示“任务不存在” | 该记录“仅管理员可见”，或还没完成 / 失败了；管理员在报告页点“设为访客可见” |
| 升级后发现旧记录全公开了 | 默认 `DEFAULT_VISIBILITY=public`。改为 `private`，再把要公开的批量设为访客可见；或 `PUBLIC_ACCESS=0` 整站私有 |
| 想彻底不让陌生人看 | `PUBLIC_ACCESS=0`（`.env` 改完重启，或“⚙ 设置”里改）：未登录只能看到登录页 |

### Google Gemini

| 现象 | 原因与解决 |
|---|---|
| `HTTP 400 … API_KEY_INVALID` | 密钥复制错误（多了空格/引号、不完整），回 AI Studio 重新复制 |
| `HTTP 400 … model` / `HTTP 404` | `GEMINI_MODEL` 写错或已下线，改为 `gemini-4-argon` 或 `gemini-3.8-flash` 试试 |
| `HTTP 403` | ① 旧式 Cloud 密钥未做 API 限制（见 1.2，限制为 Generative Language API）；② 服务器所在地区不受支持 |
| `HTTP 400 … User location is not supported for the API use` | 服务器所在地区不在 Google 的支持清单里（见 1.8）。换成 `gemini_api_cli` **没有用**，它走的是同一个接口；需要把服务部署到受支持地区的服务器，或改用 1.5 的国内兼容服务 |
| `HTTP 429` | 免费层速率/额度用完：稍等再试，或为项目开通结算 |
| `blockReason=…` | 内容触发了安全过滤，换一段文本或换服务商 |

### Gemini API CLI（gemini_api_cli）

| 现象 | 原因与解决 |
|---|---|
| `找不到命令行工具 gemini-api` | 还没安装，或 `.env` 里写的不是绝对路径：按 5.5 节装到 `/usr/local/bin`，设 `GEMINI_API_CLI_PATH=/usr/local/bin/gemini-api`，重启 |
| “无权访问该路径” / 安装脚本提示 `⚠ 服务用户 … 无法执行 …` | `gemini-api` 装在了某个用户的家目录（如 `/root/.local/bin`、`/home/rr/.local/bin`），服务用户进不去：按 5.5 节用 `sudo` 重装到 `/usr/local/bin`，再改 `GEMINI_API_CLI_PATH` |
| 自检 `✗ 没有可用的 API 密钥` | `.env` 没填 `GEMINI_API_KEY`，`gemini-api configure` 也没存过密钥：把 AI Studio 的密钥填进 `.env` 后重启 |
| `User location is not supported for the API use` | 服务器所在地区不受支持（见 1.8）。它和 `gemini` 直连是同一个接口、同一份地区清单，互相替换解决不了 |
| `API key not valid` / 认证失败（退出码 3） | 密钥复制错了（多了空格 / 引号、不完整）或已被删除：回 AI Studio 重新复制，填进 `.env` 后重启 |
| `unknown flag` / `unknown command` / 参数校验错误（退出码 2） | `gemini-api` 版本与本程序不匹配（它还在 Beta，命令行和请求格式可能变）：按 5.5 节装回核对过的 `v0.5.0`；或删掉 `GEMINI_API_CLI_ARGS` 里它不认识的参数 |
| 升级 `gemini-api` 之后突然报错 | 同上：先装回 `v0.5.0` 恢复使用，再看本程序有没有新版本 |
| `HTTP 404` / 模型不存在 / 提示 `model` 不在可选值里 | `GEMINI_API_CLI_MODEL` 写错，或这个版本的 `gemini-api` 还不认识该模型：留空用 CLI 默认，或换成 `gemini-4-argon` |
| `HTTP 429` | 与 Gemini 直连共用同一个项目的速率 / 额度：稍等再试，或为项目开通结算 |
| 提示“输出被截断” / “思考耗尽了输出额度” | 调大 `REASONING_MAX_OUTPUT_TOKENS`（如 `48000`），或把 `GEMINI_THINKING_LEVEL` 调低一档 |
| 订阅额度没减少，反而产生了 API 费用 | 这是设计如此：`gemini-api` 用 API 密钥按量计费，不是订阅入口。想用 Google AI Pro / Ultra 的额度只能走 `agy_cli` |
| 原文会不会被 Google 保存 | 程序每次请求都带 `store=false`，不让服务端保存这次对话（Interactions API 默认会保存）。免费层的数据使用政策与 1.2 的说明相同 |

### OpenAI 与兼容服务

| 现象 | 原因与解决 |
|---|---|
| `HTTP 401 invalid_api_key` | 密钥错误；用兼容服务时确认密钥是**该平台**的，而不是 OpenAI 的 |
| `HTTP 429 insufficient_quota` | 账户没有余额（ChatGPT 会员不含 API 额度），到 platform.openai.com 充值 |
| `HTTP 403 unsupported_country` | 服务器所在地区不受支持，见第 0 步 |
| `HTTP 404` | 模型名错误，或 `OPENAI_BASE_URL` 少了 `/v1`（DeepSeek 除外）；兼容服务若报 `/responses` 不存在，设 `OPENAI_API_MODE=chat` |
| 兼容服务报 `max_tokens` 超限 | 程序会自动降到 8192 重试；仍失败就把 `MAX_OUTPUT_TOKENS` 调到对方允许的值 |
| Ollama 连不上 | 确认 `ollama serve` 在运行、模型已 `ollama pull`；Ollama 须与本程序在同一台机器 |

### OpenRouter

| 现象 | 原因与解决 |
|---|---|
| `HTTP 401 User not found` | 密钥错误或已删除，到 Settings → Keys 重新创建 |
| `HTTP 402` | 余额不足（或该密钥的额度上限已用完），到 Settings → Credits 充值 |
| `HTTP 403` / `Author … is banned` | 上游厂商对你的账户所在地区不提供服务（见 1.6 的说明），或内容被审核拦截 |
| `HTTP 404 No endpoints found` | 模型名写错（要带 `anthropic/`、`google/`、`openai/` 前缀），或设置的 `OPENROUTER_PROVIDER_ORDER` / 隐私设置把所有上游都排除了 |
| 费用比预期高 | 确认在用新版程序（自带缓存断点）；`OPENROUTER_PROVIDER_ORDER` 留空以启用粘性路由；在 OpenRouter 的 Activity 页面查看每次请求的缓存命中情况 |

### Anthropic Claude

| 现象 | 原因与解决 |
|---|---|
| `HTTP 401` | 密钥错误 |
| `HTTP 403` | 无权限或服务器所在地区不受支持 |
| `HTTP 404` | 模型名错误，检查 `ANTHROPIC_MODEL`（如 `claude-opus-5-5`、`claude-sonnet-5-5`） |
| `HTTP 429` / `529` | 额度不足 / 服务繁忙，程序会自动退避重试；持续出现请检查控制台余额与速率限制 |

### 付费订阅 CLI 模式（claude_cli / codex_cli / agy_cli）

| 现象 | 原因与解决 |
|---|---|
| `找不到命令行工具 /root/.local/bin/codex` / “无权访问该路径” | CLI 是用 **root** 装和登录的，服务却以 `reflexive`（或别的用户）运行，进不了 `/root`。按**第 5 步**以 rr 重装登录（见其中“已经用 root 装过、登录过 CLI 了怎么办”），第 6 步用 `SVC_USER=rr` 重装，第 7 步改成 `/home/rr/...` 路径 |
| `找不到命令行工具 codex` | `.env` 里写的不是绝对路径：把 `*_CLI_PATH` 设为 `which codex` 的输出（如 `/home/rr/.local/bin/codex`），重启 |
| `✗ 未登录` / `authentication required` / `Not logged in` | 用**服务的运行用户**（rr）重新登录（第 5 步）。安装完成时打印的“服务运行用户”不是 rr 的话，在 `~/reflexive-reader` 里执行 `sudo SVC_USER=rr bash deploy/install_ubuntu.sh` |
| 安装脚本提示 `⚠ 服务用户 … 无法执行 …` | 同第一行：CLI 装在了服务用户进不去的地方 |
| `unknown option` / `unknown flag` | CLI 版本太旧：`claude update`、重跑 Codex 安装脚本（或 `npm i -g @openai/codex@latest`）、`agy update`；或删掉 `*_CLI_ARGS` 里不支持的参数 |
| `订阅额度或速率已达上限` / `usage limit` / `429` | 订阅的 5 小时或每周额度用完了：等额度重置，减少反身轮数，或换更轻的模型 |
| `超过 1200 秒未完成` | 长文档 + CLI 冷启动较慢：调大 `CLI_TIMEOUT`（如 `2400`），或调小 `MAX_DIRECT_CHARS` |
| 自检显示 `⚠ 将保留 ANTHROPIC_API_KEY…` | 设置了 `CLI_KEEP_API_KEYS=1`，CLI 会改用 API 按量计费；想走订阅就改回 `0` |
| agy 提示需要信任文件夹 / 卡住无输出 | 设 `CLI_WORKDIR=/home/rr/rr-cli-work`，然后（👤 rr）`mkdir -p ~/rr-cli-work && cd ~/rr-cli-work && agy`，在交互界面选择信任后退出，再重启服务 |
| `gemini_cli` 登录失败 | Gemini CLI 已停止服务个人账号登录（2026-06-18 起），Google 个人订阅请改用 `agy_cli` |
| agy 报 `Eligibility check failed … not currently available in your location` | Google 判定这个**账号**没有 Antigravity 的使用资格（按账号关联的国家 / 地区），重新登录解决不了。服务器在受支持地区的，可以改用 API 密钥的 `gemini` 或 `gemini_api_cli`（按量计费，不走订阅），详见 1.8 |
| 想确认是否真的走了订阅 | Claude：`claude auth status` 显示订阅账号；Codex：`codex login status` 显示 “Logged in using ChatGPT”；程序默认会移除 API 密钥环境变量 |
| 升级后订阅 CLI 突然不能用了 | 旧版安装脚本升级时若没写 `SVC_USER=rr`，会把服务改回 `reflexive`。新版脚本会自动沿用；已经出问题的执行 `sudo SVC_USER=rr bash deploy/install_ubuntu.sh` 即可 |

---

# 附录

## 附录 A：在自己电脑上快速试用

适合在自己的 Ubuntu 电脑（桌面版、WSL 均可）上先体验，关掉终端服务就停止。

**① 安装依赖、解压**

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip unzip
python3 --version              # 必须 3.10 或更高（22.04 自带 3.10，24.04 自带 3.12）
cd ~/Downloads                 # 或 cd ~/下载，zip 所在目录
unzip reflexive-reader.zip
cd reflexive-reader
```

**② 首次运行，生成配置文件**

```bash
chmod +x run.sh
./run.sh
```

第一次会自动：创建虚拟环境 `.venv` → 安装依赖（1~2 分钟）→ 生成 `.env` → 启动服务。
看到 `Uvicorn running on http://0.0.0.0:8000` 就说明启动成功。先按 `Ctrl + C` 停掉，去填密钥。

**③ 编辑 `.env`**：`nano .env`，写法同第 7 步（7.1 / 7.2）。用订阅 CLI 的，先按第 5 步以你自己的用户安装并登录（这里 `*_CLI_PATH` 写 `claude` / `codex` / `agy` 也行，因为 `run.sh` 继承了你的 PATH）。

**④ 自检、启动**

```bash
.venv/bin/python -m app.check          # 多个服务商用 --all
./run.sh
```

浏览器打开 **http://localhost:8000**（从本机打开、又没设置管理员时，你自动拥有管理权限；局域网里的其他电脑打开则是只读的访客）。
`run.sh` 默认监听所有网卡；订阅 CLI 模式只想自己用：`HOST=127.0.0.1 ./run.sh`。端口被占用：`PORT=9000 ./run.sh`。

剖析记录保存在 `~/.local/share/reflexive-reader`（与程序目录分离），以后换新版本代码包不会丢失；启动时终端也会打印这个路径。

**服务端 PDF（可选）**（在程序目录执行）：

```bash
sudo apt install -y fonts-noto-cjk
.venv/bin/python -m pip install -r requirements-pdf.txt
.venv/bin/python -m playwright install --with-deps chromium     # 约 150 MB，会用 sudo 安装 Chromium 的系统依赖
.venv/bin/python -m app.check                                    # 末尾应显示：[PDF 导出] ✓ 服务端排版 … 中文字体 ✓
```

然后重启 `./run.sh`。Chromium 默认装在 `~/.cache/ms-playwright`。

**升级**：

```bash
cd ~
unzip -o reflexive-reader.zip -d rr-new        # 解压新版本到新目录
cp ~/reflexive-reader/.env rr-new/reflexive-reader/.env     # ★ 把旧配置带过来
cd rr-new/reflexive-reader
./run.sh                                        # 首次会建虚拟环境；看到“启动”字样后按 Ctrl+C 停止
# 仅第一次从“记录存在程序目录里”的旧版本升级时需要：导入旧目录里的记录
.venv/bin/python -m app.library import ~/reflexive-reader/data/jobs
./run.sh                                        # 正式启动
```

确认无误后可以删掉旧目录，或者把新目录改名替换旧目录。想用服务端 PDF 的，升级后再执行一次上面的 PDF 命令（新目录的 `.venv` 是新建的）。

## 附录 B：手动逐步安装（不用一键脚本）

想弄清楚一键脚本每一步在做什么时参考（👤 rr，在 `~/reflexive-reader` 里）。订阅 CLI 模式：下文所有 `reflexive` 换成 `rr`，并跳过 B-1 的 `useradd`（`gemini_api_cli` 不算订阅 CLI，照默认的 `reflexive` 做，另按 5.5 节把 `gemini-api` 装到 `/usr/local/bin`）。

**B-1 复制到 /opt 并创建专用用户**

```bash
sudo apt install -y python3 python3-venv python3-pip
sudo mkdir -p /opt/reflexive-reader
sudo cp -r ~/reflexive-reader/. /opt/reflexive-reader/
sudo useradd --system --home /opt/reflexive-reader --shell /usr/sbin/nologin reflexive
```

**B-2 创建虚拟环境、安装依赖**

```bash
cd /opt/reflexive-reader
sudo python3 -m venv .venv
sudo .venv/bin/python -m pip install --upgrade pip
sudo .venv/bin/python -m pip install -r requirements.txt
```

**B-3 配置 .env**

```bash
sudo cp .env.example .env
sudo nano .env                 # 写法同第 7 步
```

**B-4 数据目录与权限**

```bash
sudo mkdir -p /var/lib/reflexive-reader
echo 'DATA_DIR=/var/lib/reflexive-reader' | sudo tee -a /opt/reflexive-reader/.env
sudo chown -R reflexive:reflexive /opt/reflexive-reader /var/lib/reflexive-reader
sudo chmod 600 /opt/reflexive-reader/.env
```

> service 文件里已写好 `Environment=DATA_DIR=/var/lib/reflexive-reader` 和 `StateDirectory=reflexive-reader`；写进 `.env` 是为了让 `app.check`、`app.library` 等命令行工具也用同一个目录。

**B-5 自检，然后注册为系统服务**

```bash
cd /opt/reflexive-reader
sudo -u reflexive .venv/bin/python -m app.check

sudo cp deploy/reflexive-reader.service /etc/systemd/system/
sudo nano /etc/systemd/system/reflexive-reader.service     # 订阅 CLI 模式：把 User= / Group= 改成 rr
sudo systemctl daemon-reload
sudo systemctl enable --now reflexive-reader
sudo systemctl status reflexive-reader      # 看到绿色 active (running) 即成功，按 q 退出
```

此时服务监听在 `127.0.0.1:8000`（只允许本机访问）。

**B-6 安装 Nginx 反向代理**

```bash
sudo apt install -y nginx
sudo cp /opt/reflexive-reader/deploy/nginx-reflexive-reader.conf /etc/nginx/sites-available/reflexive-reader
sudo nano /etc/nginx/sites-available/reflexive-reader
```

把 `server_name example.com;` 改成你的域名；没有域名就写 `server_name _;`。保存后：

```bash
sudo ln -sf /etc/nginx/sites-available/reflexive-reader /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t                 # 显示 syntax is ok / test is successful
sudo systemctl reload nginx
```

然后回到第 9 步（设置管理员）继续。

## 附录 C：订阅 CLI 的工作方式

- 每次调用都在一个**空的临时目录**里启动 CLI，原文和指令通过 stdin 传入，并要求模型不要运行命令、不要读写文件。Claude Code 会被直接关掉全部工具；Codex 以只读沙箱运行；agy 的工具在无人值守模式下需要审批的操作都会被自动拒绝。程序**不会**使用 `--dangerously-skip-permissions` 一类参数。
- 默认会把 `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` / `GEMINI_API_KEY` 从 CLI 的环境变量中**移除**。否则 CLI 会优先用 API 密钥按量计费，而不是走订阅。确实想走 API 计费时，设 `CLI_KEEP_API_KEYS=1`。
- 结构化输出优先用 CLI 的原生 Schema 参数（`--json-schema` / `--output-schema`）。CLI 版本过旧不支持时，程序会自动退回“提示词内 Schema + 从文本提取 JSON + 失败修复重试一次”。
- 为什么必须“同一个用户”：CLI 的登录信息在安装 / 登录它的用户家目录里（如 `~/.codex`、`~/.claude`）。systemd 服务以 `User=` 指定的用户运行，并自动使用该用户的家目录；服务的 PATH 不含 `~/.local/bin`，所以 `*_CLI_PATH` 要写绝对路径。service 文件没有启用 `ProtectHome`，服务可以读写该用户家目录里的 CLI 登录信息。

**Gemini API CLI（`gemini_api_cli`）不是订阅 CLI，有几处做法正好相反：**

- **密钥要保留**：`GEMINI_API_KEY` 不会被移除，而是原样传给 `gemini-api`（`CLI_KEEP_API_KEYS` 对它不起作用）。`.env` 没填时，`gemini-api` 才会去读 `gemini-api configure` 保存的密钥。
- **一次纯模型调用**：程序执行的是 `gemini-api generate --body @请求文件 --output-format json --no-interactive`。`generate` 不带任何工具、不读工作目录，所以不需要“不要运行命令”一类的约束，也不存在信任文件夹的问题。
- **原文走文件、不走命令行参数**：整个请求体（含原文）写成一个 JSON 文件放在只有服务用户能进入的临时目录里，调用一结束就删除；原文再长也不受命令行长度限制。
- **不让服务端留存**：请求体里固定带 `stream=false`（一次取回完整结果）和 `store=false`（Interactions API 默认会在服务端保存对话，这里显式关闭）。
- **结构化输出**用接口的 `response_format`（JSON Schema）；模型或版本不支持时自动退回“提示词内 Schema + 提取 JSON + 修复重试一次”。`GEMINI_THINKING_LEVEL`、`REASONING_MAX_OUTPUT_TOKENS` 同样生效，模型不接受的生成参数会自动去掉后重试。
- **不需要“同一个用户”**：没有登录信息要读，所以服务用默认的 `reflexive` 即可，只要它能执行 `GEMINI_API_CLI_PATH` 指向的文件。
- 与其他命令行后端一样，同一时间只跑一个 `gemini-api` 调用。

## 附录 D：离线体验与测试（不需要任何 API Key）

想先确认程序本身能跑通，可以用内置的假模型（输出是占位文字）：

```bash
LLM_PROVIDER=fake ./run.sh
```

想预览“模型状态”和“多模型对比”，可以加几个模拟故障的假模型（不联网）：

```bash
LLM_PROVIDER=fake FAKE_MODELS=fake,fake-b,sim-503,sim-429,sim-timeout,sim-degraded ./run.sh
```

`sim-503` 会被检测为“服务过载”、`sim-429` 为“限流”、`sim-timeout` 为“超时”、`sim-degraded` 为“降级可用”（还有 `sim-401`、`sim-402`、`sim-404`、`sim-500`、`sim-network`、`sim-blocked`、`sim-invalid` 等）。

运行测试（含各服务商请求构造与响应解析的模拟测试，不联网、不花钱）：

```bash
LLM_PROVIDER=fake .venv/bin/python -m pytest -q
```

## 附录 E：目录结构

```
reflexive-reader/
├── app/                 后端（FastAPI）
│   ├── llm.py           多服务商客户端：Gemini / OpenAI / OpenAI 兼容 / OpenRouter / Claude / 假模型
│   ├── config.py        配置读取（.env）
│   ├── runtime.py       网页设置：白名单参数的校验、保存（settings.json）与热生效
│   ├── orders.py        五阶框架定义——想改分析结构就改这里
│   ├── pipeline.py      编排与反身回写循环
│   ├── cli_llm.py       命令行后端：订阅 CLI（Claude Code / Codex / Antigravity / Gemini CLI）与 Gemini API CLI（API 密钥）
│   ├── check.py         部署自检（--all 检查全部服务商）
│   ├── store.py         记录存储（索引 + 原文库 + 按需加载 + 旧目录自动迁移）
│   ├── library.py       资料库：整理元数据、导入/导出、原文指纹、命令行 python -m app.library
│   ├── health.py        模型状态检测与失败分类（不重不漏的标签体系）
│   ├── runner.py        任务排队（并发上限、命令行后端串行）
│   ├── export_pdf.py    服务端 PDF 排版（Playwright + 无头 Chromium，可选）
│   ├── auth.py          访问权限：访客 / 管理员、scrypt 密码、签名 Cookie、登录限流、跨站检查
│   ├── users.py         管理员账号命令行 python -m app.users
│   └── …
├── static/              前端页面（含离线图表库 vendor/mermaid.min.js）
├── examples/            内置示例：城市交通拥堵
├── deploy/              systemd 服务、Nginx 配置、一键安装脚本
├── tests/               离线测试
├── .env.example         配置模板（各服务商配置都在里面）
├── run.sh               一键启动（本机试用）
├── requirements.txt
└── requirements-pdf.txt 可选：服务端 PDF 导出依赖

服务器上：
/opt/reflexive-reader/             程序（一键脚本复制过来；含 .venv、.env、.playwright）
/var/lib/reflexive-reader/         数据目录（见维护篇“数据存放在哪里”）
/etc/systemd/system/reflexive-reader.service   系统服务
/etc/nginx/sites-available/reflexive-reader    Nginx 站点
```
