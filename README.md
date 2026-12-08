# 五阶反身阅读器 · Reflexive Reader

上传一本书、一篇论文、一篇文章、一段访谈视频或播客链接，程序会：

1. **零阶 · 体裁**：识别媒介、Adler 大类、体裁（可多选加权），给出文本在一至四阶上的**运作强度与在场画像**，并为每一阶制定分析计划；
2. **一阶 · 证明**：重建词义、命题、论证链，按 Adler 四种批评检验，设计可证伪的检验；
3. **二阶 · 生成**：重建状态变量、生成规则、因果链接与反馈回路，自动绘制因果回路图，做情景推演；
4. **三阶 · 学习**：找出需要学习的参数/规则/结构，设计“预测 → 误差 → 更新”的元规则与自适应策略；
5. **四阶 · 反身**：审计隐含目标、替代目标、定义权、观察者效应，**并审计本次分析自身的零至三阶，下达修订指令**；
6. **回写迭代**：从被指令的最低阶起向上重跑，再由四阶复审，直到收敛 / 只剩次要建议 / 达到轮数上限；
7. **跨阶综合 & 深度改写**：输出五阶矩阵、跨阶洞见、阶间张力、迭代演化史、重读问题，并可基于全量原文与审计批判生成**单模型深度改写**或**跨模型辩证改写**。

> 阶次的定义原则是**不变量上移**：每升一阶，上一阶被固定的东西变成可修订的。
> 体裁是横轴，阶次是纵轴——任何体裁都能在任一阶上被分析，但文本自身的运作强度不同。

## 最新特性一览

- **多媒体网址与音视频/字幕全栈解析**：支持 YouTube、B 站（支持 HTTP Range 防 CDN 567、网页 Cookies 解锁云机房 412 风控及免费 AI 字幕）、小宇宙、Apple Podcasts、Podcast RSS、Vimeo、TED、网页嵌入式音视频与本地音视频/SRT/VTT 上传；优先免额度抓字幕/文字稿，无字幕时自动调用 Gemini 原生多模态或 OpenAI 兼容 ASR 转写并本地缓存。
- **工业级容错 EPUB 解析**：严格 XML 失败时自动降级至禁用外部实体的 `lxml` 安全容错恢复（防 XXE），兼容 KindleUnpack 注释含 `--`、GB18030、URL 编码/大小写路径以及缺失 `container.xml` / `spine` / OPF 兜底与 DRM 提示。
- **双层超大文本无损架构 & 持久会话**：第一层按中英文真实 Token 估算准入（`agy_cli` / `codex_cli` 持久会话支持整书全量原文直读与高 KV 缓存命中，英文原著可达 130 万+ 字符单窗无损）；第二层面向超 1M 窗口提供**分卷无损直读 + 本地 100% 原文按需回查（verbatim retrieval）**，并支持**全链路断点续传与跨模型接力**。
- **三阶段全量上下文深度改写（单模型 + 跨模型辩证）**：先通读全量原文与全部审计批判规划全覆盖篇章蓝图，再逐章独立满额精写，最后核验幕后审计台账与四阶自审；体裁原生独立成篇，支持多版本切换执笔模型、单版本/全部删除与五格式独立导出。
- **全站五格式导出（含出版级 Word `.docx`）**：单篇剖析、多模型对比、单模型改写、跨模型改写均支持 **Markdown / JSON / HTML / PDF / Word (`.docx`)** 导出。
- **网页只写安全弹窗**：管理员登录后可在网页「⚙ 设置」中直接弹窗配置全部 **5 项 API 密钥**（含即时连通性测试）与 **媒体站点 Cookies（YouTube / B站）**，以 `0600` 权限落盘数据目录、不入 Git、永不回传明文、**立即生效免重启**。

## 快速开始

```bash
sudo apt install -y python3 python3-venv python3-pip   # Ubuntu 22.04+（需 Python 3.10+）
./run.sh                    # 首次运行生成 .env → 选服务商并填密钥 → 再次 ./run.sh
.venv/bin/python -m app.check   # 自检 API 连通性（会做一次真实的结构化输出调用）
# 打开 http://localhost:8000
```

服务器长期部署（systemd + Nginx/Caddy + HTTPS）见 **[DEPLOY_UBUNTU.md](DEPLOY_UBUNTU.md)**。

## 访问权限：访客浏览，管理员剖析

网址可以直接分享给别人看，又不会让别人消耗你的 API / 订阅额度：

| 身份 | 怎么进入 | 能做什么 |
|---|---|---|
| **访客** | 打开网址即可，无需登录 | 浏览资料库中**已完成且访客可见**的记录及改写稿；导出 Markdown / JSON / HTML / PDF / Word（导出只读已存结果，**不调用模型、不耗 token**） |
| **管理员** | 侧栏底部“管理员登录” | 上传文件 / 网址 / 粘贴、选服务商与模型、开始五阶剖析、断点续传/换模型接力、多模型重跑、深度改写与版本删除、网页配置参数/密钥/Cookies、整理与导入资料库、设置记录可见性（可批量） |

- **不开放注册、不用数据库**。管理员账号来自 `.env` 的 `APP_USER` / `APP_PASSWORD`，或命令行（保存在数据目录 `users.json`，密码为 scrypt 哈希）：

  ```bash
  .venv/bin/python -m app.users add 张三        # 新增管理员（交互输入两次密码）
  .venv/bin/python -m app.users passwd 张三     # 改密码（该账号的旧登录立即失效）
  .venv/bin/python -m app.users list | del 张三 | logout-all
  .venv/bin/python -m app.users hash            # 生成 scrypt 哈希，可直接填进 APP_PASSWORD
  ```

- **一个管理员都没配置时**，只有本机（`127.0.0.1`）访问拥有管理权限，从其他电脑打开的人都是访客。
- 登录状态保存在签名 Cookie（HttpOnly、SameSite=Lax，HTTPS 下自动加 Secure）；同一 IP 登录失败过多会暂停登录；跨站提交一律拒绝。
- `PUBLIC_ACCESS=0`：整站私有，未登录只能看到登录页。`PUBLIC_SOURCE_TEXT=0`（默认）：访客看不到上传的原文（含开头摘录），导出的 JSON / HTML / Word 也不附原文。
- `DEFAULT_VISIBILITY=public|private`：未单独设置过的记录（包括升级前的旧记录）对访客是否可见。内置示例总是可见。
- 访客的服务端 PDF 导出按 IP 限流（`GUEST_PDF_PER_HOUR`，默认每小时 10 次；超出后仍可用浏览器“打印 → 另存为 PDF”）。

全部选项见 [.env.example](.env.example) 第 3 步。

## 网页设置：热更新参数与只写脱敏弹窗

管理员登录后，侧栏底部“⚙ 设置”（地址 `#settings`）支持两类**立即生效、无需重启、升级不丢失**的在线配置（全部位于数据目录、与 Git 仓库隔离、权限 `0600`）：

| 类别 | 可在网页修改 / 弹窗配置 | 刻意保持 `.env` 只读（防 SSRF / RCE / 自锁） |
|---|---|---|
| **白名单运行参数**（`settings.json`） | 默认服务商、菜单可选服务商（`LLM_PROVIDERS`）、各家默认模型与候选模型、推理强度、`OPENAI_API_MODE`、`CLI_KEEP_API_KEYS`、反身轮数、输出语言、严格分阶、长文与超窗参数（`MAX_DIRECT_TOKENS` / `ULTRA_LONG_MODE` / `EVIDENCE_RETRIEVAL` / `AGY_SESSION_*` / `CODEX_SESSION_*` / `REWRITE_MAX_CHARS`）、音视频转写参数、上传/导入上限（`MAX_UPLOAD_MB` / `MAX_IMPORT_MB`）、超时与健康阈值、访客权限、`PDF_ENGINE` | 接口地址 `*_BASE_URL` / `ASR_API_URL`（防止通过改写上游地址套取已有密钥） |
| **只写敏感凭据弹窗**（`secrets.json` / `media-cookies.txt`） | 全部 5 项 API 密钥（`GEMINI_API_KEY`、`OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、`OPENROUTER_API_KEY`、`ASR_API_KEY`，支持保存后即时实测连通性）与 **媒体站点 Cookies（YouTube / B站）**（支持上传 Netscape `cookies.txt` 或直接粘贴 `SESSDATA=...; buvid3=...`，支持多站点合并与一键清除；**接口永不回传明文**，仅显示脱敏摘要） | CLI 路径 / 追加参数 / 工作目录（防远程命令执行）、数据目录 `DATA_DIR`、并发线程数 `MAX_CONCURRENT_JOBS`、管理员账号、签名密钥 `SECRET_KEY`、Cookie 与反向代理配置 |

网页上改过的参数优先于 `.env`，每项均可一键“恢复”到 `.env` / 默认值；模型名只允许字母、数字和 `. _ : / @ + -`，且不能以 `-` 开头（避免被 CLI 当作参数）。

## 支持的输入媒介与多媒体解析

### 文档与电子书
- **文件**：PDF（扫描版需先 OCR）、**EPUB**、DOCX、TXT、Markdown、HTML、字幕文件（`.srt` / `.vtt`）。
- **容错 EPUB 引擎**：面对 KindleUnpack / Calibre 转换的常见非标准中文电子书（如 `content.opf` 注释含非法 `--`、未转义 `&`、GB18030 编码、URL 百分号编码中文路径、大小写不匹配、缺失 `META-INF/container.xml` 或 `<spine>`），自动启用禁用外部实体的 `lxml` 容错恢复与结构兜底，完整提取全书章节；加密书籍自动识别并提示 DRM。
- **网页与粘贴**：普通文章网址自动提取正文；在“粘贴”框中直接粘贴单条网址也会自动路由到网址抓取引擎。

### 视频、音频与播客网址
在“网址”栏直接粘贴公开音视频/播客链接，或在“文件”栏直接上传本地音视频（MP3 / M4A / WAV / OGG / OPUS / FLAC / MP4 / WEBM / MOV / MKV 等），系统自动按**零成本优先、云端转写兜底**的三层管线提取带时间戳的完整逐字稿，并按规范化网址哈希本地缓存（`_cache/`）：

1. **第一层（零成本原站文本）**：提取 YouTube 原站/自动字幕、B 站 CC / 登录态免费 AI 字幕（`ai-zh`）、播客 RSS 原生 `<podcast:transcript>`、网页 JSON-LD `transcript` 与 `<video><track>` 字幕轨。
2. **第二层（Gemini 原生多模态理解）**：无字幕或遇到云主机 IP 字幕验证（如 YouTube）时，优先由 `GEMINI_API_KEY`（REST）或 `gemini-api` CLI 直读公开 YouTube 视频或上传音轨转写（支持最大 2 GB / 长访谈自动续写拼接）。
3. **第三层（受控音轨拉取 + ASR 兜底）**：支持 B 站官方 `playurl` DASH 1 MiB HTTP Range 分片拉取纯音轨（避开 P2P/mcdn CDN 的 `HTTP 567` 拦截）、小宇宙与 Apple Podcasts / Podcast RSS 单集流式拉取，以及 `yt-dlp` 通用音轨提取，再送 Gemini 或 OpenAI 兼容语音转写接口（Whisper / Groq / SiliconFlow 等；超 24 MB 自动 `ffmpeg` 分段）。
4. **云主机风控解除（B 站 412 / YouTube 验证）**：在网页「⚙ 设置 → 媒体站点 Cookies（YouTube / B站）」弹窗粘贴浏览器 Cookie（如 `SESSDATA=...; bili_jct=...; buvid3=...`）或上传 `cookies.txt`，按目标域名严格隔离携带（含 `#HttpOnly_` 条目），即可解除 B 站未登录 `HTTP 412` 风控并自动解锁免费 AI 字幕。

## 支持的模型服务商

在 `.env` 或网页设置中配置 `LLM_PROVIDER`（留空则按已填写的密钥自动选择）：

| LLM_PROVIDER | 需要的变量 | 默认模型 | 结构化输出与会话能力 |
|---|---|---|---|
| `gemini` | `GEMINI_API_KEY` | `gemini-4-argon` | generateContent + `responseJsonSchema` |
| `openai` | `OPENAI_API_KEY` | `gpt-6.1-sol` | 官方：Responses API + 强制函数调用 |
| `openai` + `OPENAI_BASE_URL` | 对方平台的密钥 | 自填 | 兼容接口：Chat Completions 工具调用 → JSON 模式 → 提示词 JSON 自动降级 |
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-opus-5-5` | Messages API + 强制 tool_use + prompt caching |
| `openrouter` | `OPENROUTER_API_KEY` | `anthropic/claude-sonnet-5.5` | Chat Completions 强制工具调用 + `cache_control` 缓存断点 + 粘性路由 |
| `claude_cli` | 无需密钥：本机已登录 Claude Code（Pro/Max 订阅） | CLI 默认 | `claude -p --json-schema`（`structured_output`） |
| `codex_cli` | 无需密钥：本机已登录 Codex CLI（ChatGPT Plus/Pro 订阅） | CLI 默认 | `codex exec --output-schema` + **无损全量持久线程会话**（`codex exec resume`，高 KV 缓存命中） |
| `agy_cli` | 无需密钥：本机已登录 Antigravity CLI（Google AI Pro/Ultra 订阅） | CLI 默认 | `agy --input-format stream-json --json-schema` + **无损全量流式会话**（`--resume`，动态探测 `agy models` 实时可用模型） |
| `gemini_cli` | Gemini CLI（仅 API 密钥 / 企业版许可） | CLI 默认 | 提示词 JSON |
| `gemini_api_cli` | `GEMINI_API_KEY` + 本机装有 `gemini-api`（**按 API 用量计费，不是订阅**） | CLI 默认（`gemini-4-hydrogen`） | `gemini-api generate --body @…`：Interactions API + `response_format.schema` |
| `fake` | — | — | 离线假数据，仅测流程 |

OpenAI 兼容接口可接 DeepSeek、通义千问、Kimi、本机 Ollama / vLLM 等，示例见 [`.env.example`](.env.example)。
OpenRouter 用一个密钥即可切换 Claude / GPT / Gemini（模型名如 `google/gemini-4-argon`）。

`*_cli` 订阅模式：程序在空临时目录中以子进程调用 CLI，禁止工具调用，原文经 stdin 传入，默认移除 API 密钥环境变量以确保走订阅额度；原生 Schema 不可用时自动退回“提示词 JSON + 修复重试”。**仅限本人在自己机器上使用**，配置见 [DEPLOY_UBUNTU.md](DEPLOY_UBUNTU.md) 1.7 与第 5 步。

`gemini_api_cli` 用 **API 密钥**认证、按用量计费，**不消耗 Google AI Pro/Ultra 订阅额度**，程序会保留 `GEMINI_API_KEY`；其计费与地区政策与 `gemini` 直连一致，区别只是经由官方 CLI 走 Interactions API。

未配置密钥时仍可浏览内置示例“城市交通拥堵”（`examples/`），查看完整报告结构。

### 在网页上切换服务商与模型

左侧表单的“服务商 / 模型”是两个下拉菜单：

- `LLM_PROVIDERS=claude_cli,gemini,openrouter`：列出可切换的服务商（第一个为默认）。留空时自动列出已填密钥的 API 服务商；`*_cli`（订阅 CLI 与 `gemini_api_cli`）**只有显式写进来**才会出现在菜单里。未配置好的显示为灰色“（未就绪）”。
- `GEMINI_MODELS=…`、`OPENROUTER_MODELS=…`、`AGY_CLI_MODELS=…` 等：每家的候选模型；`AGY_CLI_MODELS` 留空时自动执行 `agy models` 动态发现当前账号可用清单，其他家留空用内置常见型号。菜单末尾“自定义…”可临时输入任意模型名。
- `.venv/bin/python -m app.check --all` 逐个自检菜单里的全部服务商。

### 模型状态（按需检测，不重不漏）

表单里显示所选模型的状态标签，“全部模型 →”打开状态面板，可逐个或一次检测全部。检测会**真实调用一次**模型（极小的结构化输出任务，不重试），因此**从不自动运行**；“未配置”无需调用即可确定。每次检测必定落在、且只落在下表一个标签上：

| 分组 | 标签 | 典型来源 |
|---|---|---|
| 可用 | 正常 / 降级可用 | 成功；降级 = 走了 JSON 降级路径、修复重试或响应过慢 |
| 配置 | 未配置 / 认证失败 / 无权限 / 模型不存在 | 无密钥或 CLI；401、CLI 未登录；403、地区限制；404、模型名错误 |
| 请求 | 输入超限 / 请求被拒 | 413、上下文超限；其他 4xx（参数不支持等） |
| 账户 | 额度耗尽 / 限流 | 402、余额/订阅用量耗尽；429 每分钟限额 |
| 服务 | 服务过载 / 服务端错误 | 503、529；500、502 等 5xx |
| 网络 | 超时 / 网络不通 | 客户端超时、408、504、524；DNS、代理、TLS |
| 输出 | 内容拦截 / 输出不合法 | 安全策略拒绝；空输出、截断、非 JSON |
| 其他 | 未知错误 | 以上都不命中 |

剖析任务出错时，报告页与资料库也会显示同一套失败标签。

### 多模型对比：并排，不是版本

表单中“＋ 同时用其他模型剖析（对比）”，或报告页“用其他模型重新剖析”（复用原文库里的原文，不必重新上传），每个模型生成一条**独立记录**，按**原文指纹**（规范化全文的 SHA-256 前 16 位）自动归为一组，在“⇆ 对比”视图中并排比较：模型卡片（状态、耗时、令牌/费用、迭代轮数）、一致与分歧、阶次结构判定、五阶在场与强度矩阵、各阶要点与综合摘要并排，并支持将整份对比报告导出为 **Markdown / JSON / HTML / PDF / Word (`.docx`)**。

不用“版本迭代”表达，是因为不同模型的剖析是**相互独立的平行观察**：没有先后、没有修订关系；“版本”在本程序里专指同一次剖析内部、由第四阶反身审计回写形成的修订（时间轴）。

### 严格分阶：原文没有的阶次，直接说没有

零阶为一至四阶各给出**原文在场判定**（显性 / 隐性 / 缺席 + 判定依据 + 原文引文），并给出“阶次结构判定”（如“一阶为主；二阶隐性；三阶缺席”）。开启严格分阶（默认，`STRICT_ORDERS=1`，表单可逐次切换）时：

- 判为**缺席**的一至三阶**不调用模型**，报告中显示“○ 原文缺席”卡片与判定依据，不为五阶齐全而强行补写；
- 第四阶总会运行（它审计的是分析本身），若在原文中找到可定位的依据，可**推翻缺席判定**并补做该阶；
- 各阶输出分两层：原文本身的内容，与分析者超出原文的重建 / 建议（单列为“分析者扩展 · 非原文”）。

## 论文级深度改写与跨模型辩证改写

对于论文、评论、报告与音视频访谈逐字稿等非书籍文本（默认等效体量 ≤ `REWRITE_MAX_CHARS`，书籍/教材/小说/EPUB 自动排除），可在**单篇剖析报告页**发起“深度改写”，或在**多模型对比页**发起“跨模型辩证深度改写”：

- **三阶段全量上下文精写引擎**：
  1. **全量蓝图规划**：通读完整原文与全部五阶审计批判（跨模型模式综合多模型共识与分歧），清点原文全部核心版图，避免局部改写或漏章；
  2. **逐章独立满额精写**：按蓝图逐章展开、完整保留原文上下文（超长文配合本地原文精确回查），以原文所属体裁的自然语态独立立言，杜绝“五阶八股”与“回应评审腔”；
  3. **终稿摘要与幕后自审**：核验全部重大审计批判的落实台账，并做四阶反身自审（正文纯净可读，审计台账与自审收纳于附录）。
- **多版本管理与删除**：每次“重新改写”可自由切换执笔模型与特别指令，生成独立新版本（`v1 / v2 / …`）而不覆盖旧版；支持删除单个版本或清空全部改写版本。
- **五格式独立导出**：任意改写版本均可零调用成本导出 **Markdown / JSON / HTML / PDF / Word (`.docx`)**（支持选择是否附带幕后审计附录与原文）。

## 探索：从畅销书单与论文热榜挑选内容

上传区的 **「探索」** 打开一个榜单页（仅管理员），挑一本书或一篇论文，一键填入左侧表单：

| 来源 | 说明 | 选用后 |
|---|---|---|
| 豆瓣读书 | Top 250 与新书速递；豆瓣已无公开接口，解析公开网页，被拦截时提示并退回缓存 | 上传电子书 / 以简介剖析 |
| 纽约时报畅销书 | 官方 Books API，9 个常用榜单；需要 `NYT_API_KEY`（[developer.nytimes.com](https://developer.nytimes.com) 免费申请，可在“网页设置”弹窗填写、立即生效） | 上传电子书 / 以简介剖析 |
| Amazon 畅销书 | 总榜、Kindle、商业、科学、历史；Amazon 没有公开接口，解析公开网页，被反爬拦截时提示并退回缓存 | 上传电子书 / 以简介剖析 |
| Open Library 热门 | 今日 / 本周 / 本月 / 今年，公开接口无需密钥 | 上传电子书 |
| 古腾堡公版书 | Project Gutenberg 下载排行（Gutendex 接口），可按语言筛选 | 剖析全文（EPUB / 纯文本） |
| DOAB 开放学术书 | 全球开放获取学术专著库（官方 OAI-PMH 接口，覆盖 Books / OAPEN / 学术章节） | 附 PDF/EPUB 直链的可剖析全文 / 以简介剖析 |
| Standard Ebooks 精排公版 | 高质量精排英文公版经典（官方 Atom 订阅与哲学/非虚构/文学/科幻等分类） | 剖析全文（完整在线单页全文） |
| 中文维基文库 | 中文维基文库公开古籍（儒家/道家/法家/兵家/四部丛刊等，MediaWiki 官方 API） | 剖析全文 |
| Hugging Face 热门论文 | 每日论文按社区点赞排序（最新一期 / 近 7 天） | 剖析全文（arXiv PDF 网址）/ 只剖析摘要 |
| arXiv 最新论文 | 9 个领域按提交时间倒序 | 剖析全文 / 只剖析摘要 |
| OpenAlex 高被引论文 | 10 个学科近 12 个月被引最多的论文；`OPENALEX_API_KEY` 可选（提高限额，可在网页设置弹窗填写） | 开放获取的剖析全文 / 只剖析摘要 |
| bioRxiv / medRxiv 预印本 | 生物学 / 医学预印本最近 7 天的新论文（官方接口） | 剖析全文 / 只剖析摘要 |
| Semantic Scholar 热门 | 8 个学科近期高被引论文（Graph API）；`SEMANTIC_SCHOLAR_API_KEY` 可选（避免共享 IP 限流） | 开放获取的剖析全文 / 只剖析摘要 |
| PubMed Central (PMC) | NIH 生物医学开放获取全文库（官方 E-utilities API，8 个主题） | 剖析全文（PMC 完整全文） |
| DOAJ 开放获取期刊 | 全球同行评审开放获取期刊最新论文（官方公开 API，涵盖哲学/经济/社科/法学/医学等 10 学科） | 剖析全文（PDF / HTML 全文）/ 只剖析摘要 |

畅销书一般没有可合法获取的全文：请上传自己持有的电子书，或先用简介做一次轻量剖析。不接入 Z-Library、Sci-Hub 等传播盗版内容的站点。
榜单在内存中缓存 `EXPLORE_CACHE_MINUTES` 分钟（默认 60，“刷新”可强制重取）；上游失败时显示上次成功的结果并提示，某个来源不可用不影响其他来源。

## 资料库：剖析记录的保存、整理、导入导出

**记录不再随程序目录丢失。** 记录保存在独立的数据目录：

| 运行方式 | 数据目录 |
|---|---|
| `./run.sh`（默认） | `~/.local/share/reflexive-reader` |
| systemd 安装脚本 | `/var/lib/reflexive-reader` |
| 自定义 | `.env` 中 `DATA_DIR=` |

旧版本放在“程序目录/data/jobs”的记录，新版本首次启动时会**自动复制**过来（只复制一次）。

数据目录与代码完全分开，**升级只需要换代码包**，资料不用随包搬运：

```
<数据目录>/
  jobs/<记录ID>.json        完整报告（含单模型改写多版本、断点检查点与运行日志）
  compare_rewrites/         跨模型辩证深度改写多版本记录
  sources/<指纹>.txt         原文库：按原文指纹去重保存，多模型对比共用一份；无引用时自动清理
  _cache/                   多媒体网址转写与长文分块共享缓存
  index.json                摘要索引（可删，自动重建）
  users.json                命令行添加的管理员（scrypt 哈希）
  secret.key                登录 Cookie 签名密钥（自动生成）
  settings.json             网页设置（白名单运行参数，权限 0600）
  secrets.json              网页只写弹窗保存的 API 密钥（权限 0600，绝不回传明文）
  media-cookies.txt         网页只写弹窗保存的媒体站点 Cookies（权限 0600，绝不回传明文）
  health.json               模型状态检测结果
```

换服务器：网页“备份全部（ZIP）”/ `python -m app.library export` 只含记录与原文；整个数据目录打包（`tar`）则连账号、设置、密钥与缓存一起迁移。

**原文与“重新剖析”**：重新剖析需要原文。记录缺原文时（例如从不含原文的 Markdown 导入），报告页“用其他模型重新剖析”会先请你**补全原文**（上传原文件或粘贴；与记录的原文指纹不一致时会提示确认），补全后同一原文的其它记录也能直接用。

**整理与查找**（侧栏“资料库 →”或地址 `#library`）：

- **自动分面**（来自零阶识别，无需手工）：体裁、学科、格式（EPUB / PDF / DOCX / Markdown / HTML / 网址 / 视频 / 音频 / 字幕 / 粘贴…）、主导阶次、领域、Adler 大类、服务商·模型、状态、月份；每项带计数，多选即筛选。
- **手动整理**：报告页“整理”可设置显示标题、**书架**（用 `/` 分级，如 `哲学/认识论`）、**标签**（有基于零阶的建议标签）、**备注**、**收藏**。
- **搜索语法**：关键词全文匹配，另支持 `作者:`、`标签:`、`书架:`、`格式:`、`体裁:`、`领域:`、`模型:`、`备注:` 字段限定，`-词` 排除，引号包短语。例：`标签:拥堵 格式:pdf -示例`。
- 排序（创建/更新/标题/作者/篇幅）、分组（书架/体裁/格式/主导阶次/月份）、批量（收藏、移到书架、加/去标签、可见性、导出、删除）。

**导入 / 导出**：

| 文件 | 内容 | 能否重新导入 |
|---|---|---|
| 报告页 / 对比页 / 改写页“导出 JSON” | 完整结构化数据 + 原文（访客导出时仅在 `PUBLIC_SOURCE_TEXT=1` 时含原文） | ✓（单篇剖析） |
| 报告页 / 对比页 / 改写页“导出 Markdown” | 可读报告，单篇剖析文末内嵌数据块；管理员导出时附压缩原文 | ✓（单篇剖析） |
| 报告页 / 对比页 / 改写页“导出 HTML” | 单文件离线可读：内联样式、已渲染图表（SVG）、目录、可选原文/历史版本/时间线/日志 | ✓（单篇剖析勾选原文） |
| 报告页 / 对比页 / 改写页“导出 PDF” | 与 HTML 相同的内容，A4 排版、页眉页码、书签 | ✗（阅读/归档用） |
| 报告页 / 对比页 / 改写页“导出 Word (.docx)” | 出版级精排 Word 文档（中文字体排版、目录页眉、表格、高清嵌入式图表、可选原文与附录） | ✗（阅读/编辑/归档用） |
| 资料库“备份全部 / 导出所选”（ZIP） | 多条记录 + 原文 + manifest | ✓ |
| 旧版本 `data/jobs` 目录（打包成 ZIP 或用命令行） | 旧记录 | ✓ |

PDF 由服务端无头 Chromium 生成（可选依赖：`pip install -r requirements-pdf.txt && python -m playwright install --with-deps chromium`，中文字体 `sudo apt install -y fonts-noto-cjk`）；没装时网页自动改用浏览器“打印 → 另存为 PDF”。

导入时可选择遇到同一条记录“跳过 / 覆盖 / 另存为副本”。命令行：

```bash
.venv/bin/python -m app.library info                       # 数据目录与记录数
.venv/bin/python -m app.library export ~/rr-backup.zip     # 备份全部
.venv/bin/python -m app.library import ~/rr-backup.zip /旧程序目录/data/jobs [--overwrite|--copy]
```

## 递归自指是怎么实现的

```mermaid
flowchart LR
  D[文档] --> O0[零阶 体裁] --> O1[一阶 证明] --> O2[二阶 生成] --> O3[三阶 学习] --> O4[四阶 反身]
  O4 -- "修订指令（指向 0-3 阶）" --> R{收敛？}
  R -- 否 --> RR["从最低目标阶起向上重跑<br/>（携带上一版 + 指令 + 已更新的上游）"] --> O4
  R -- 是 --> S[跨阶综合]
```

- 每一阶都以前序各阶的**最新版本**为输入；四阶额外读取**迭代历史**，先核查上一轮指令是否落实，避免重复和空转。
- 每一阶的**所有版本都保留**，界面上可切换“初版 / 第 N 轮修订”，并显示收到的指令、上游变更和修订说明。
- 终止条件：四阶判定 `converged`、没有 major 指令，或达到轮数上限（默认 3，可在界面调整）。

## 超大文本双层无损架构、成本与断点续传

- **第一层 · Token 感知无损直读与持久会话**：
  - 按中英文混合真实 Token 估算准入（`MAX_DIRECT_TOKENS` / `AGY_SESSION_MAX_TOKENS` / `CODEX_SESSION_MAX_TOKENS`），英文文本相比中文约有 3.5× 字符密度红利（115 万字符英文原著约 31 万 tokens，在 512K 窗口内仍 100% 无损直读）。
  - API 后端将原文固定在请求前缀（Claude 显式 prompt caching，OpenAI 附 `prompt_cache_key`，Gemini/DeepSeek 走自动前缀缓存）；`agy_cli` 与 `codex_cli` 自动开启持久会话模式（`stream-json + --resume` / `codex exec resume`），整书无损灌入并跨阶复用上下文与 KV 缓存。
- **第二层 · 超 1M 窗口分卷无损 + 原文按需回查（`ULTRA_LONG_MODE` & `EVIDENCE_RETRIEVAL`）**：
  - 超过单窗安全上限的超巨量文本自动进入分卷无损直读（`volumes`）或金字塔分块摘要 + 主动原文回查（`retrieval`），在各阶剖析与超长文逐章改写时按需调取本地 100% 原始 verbatim 段落核验，杜绝纯二手摘要导致的信息丢失。
- **全链路断点续传与模型接力**：
  - 每个阶次、每个分块与每轮修订均实时持久化检查点；遇到限流、超时、配额耗尽或手动取消后，可在报告页或侧栏一键“从断点继续剖析”，或**切换其他可用模型接力完成剩余步骤**（自动跳过已完成阶段，绝不浪费前期额度）。

## 扩展框架

所有阶次都在 [`app/orders.py`](app/orders.py) 中**声明式定义**：不变量、变量、核心问题、JSON Schema、分析指令。
编排器 [`app/pipeline.py`](app/pipeline.py) 只依赖 `Order` 接口；前端用通用渲染器按字段结构自动排版（新字段只需在 [`app/labels.py`](app/labels.py) 补中文标签）。
因此可以：

- 修改某一阶的结构（例如给一阶加“统计功效”字段）；
- 改写标定案例或增加领域专用指令；
- 新增阶次或替换四阶的审计规则。

## 目录

```
app/
  config.py      配置（.env 与模型目录、`agy models` 实时探测）
  runtime.py     网页设置：白名单参数（settings.json）、只写 API 密钥（secrets.json）与媒体 Cookies（media-cookies.txt）热更新
  ingest.py      文档解析 → Document（PDF / 容错 EPUB / DOCX / TXT / MD / HTML / URL 调度）
  media.py       多媒体网址与音视频/字幕引擎（YouTube / B站 / 小宇宙 / Apple Podcasts / RSS / 本地音视频 / Gemini & ASR 转写）
  longtext.py    Token 感知估算、超长文分卷无损索引与本地 verbatim 原文按需回查
  orders.py      五阶框架定义（JSON Schema Draft 2020-12 + 分析指令）
  labels.py      中文字段标签映射
  pipeline.py    五阶编排、反身回写循环、超长文分层策略与断点续传
  rewrite.py     三阶段全量上下文深度改写引擎（单模型 + 跨模型辩证、体裁原生独立成篇、多版本管理）
  llm.py         多服务商 API 客户端：Anthropic / OpenAI Responses / OpenAI 兼容 Chat（含 OpenRouter）/ Gemini / 离线假模型
  cli_llm.py     命令行后端：订阅 CLI（Claude Code / Codex CLI 持久线程 / Antigravity CLI 流式会话 / Gemini CLI）与 Gemini API CLI
  check.py       部署自检（--all 检查全部服务商、CLI 路径/版本/登录状态、PDF 引擎与中文字体）
  health.py      模型状态：不重不漏的失败分类标签与按需探针
  runner.py      任务调度（并发上限；同一命令行后端串行；改写与剖析协同）
  report_md.py   Markdown 导出（单篇剖析 / 多模型对比 / 改写稿，含 Mermaid 因果回路图与内嵌数据块）
  export_pdf.py  PDF 导出（无头 Chromium；禁用脚本、拦截网络）
  export_docx.py 出版级 Word (.docx) 导出（单篇剖析 / 多模型对比 / 单模型与跨模型改写）
  store.py       持久化存储（jobs/ + compare_rewrites/ + sources/ 原文库 + index.json 索引；旧目录自动迁移）
  explore.py     探索：豆瓣 / 纽约时报 / Amazon / Open Library / 古腾堡书单与 Hugging Face / arXiv / OpenAlex / bioRxiv 论文榜（缓存与降级）
  library.py     资料库：分面元数据、搜索、导入/导出（JSON / ZIP / Markdown 数据块）与命令行
  auth.py        访问权限：访客/管理员、scrypt 密码、签名 Cookie、登录限流、跨站提交检查
  users.py       管理员账号命令行（python -m app.users add / passwd / del / list / hash / logout-all）
  main.py        FastAPI 接口
static/          前端（原生 HTML/CSS/JS，静态资源 Cache-Control: no-cache）
examples/        内置示例：城市交通拥堵
tests/           离线测试套件（265 项用例，LLM_PROVIDER=fake，全链路模拟 HTTP 与假 CLI）
```

## 测试

```bash
LLM_PROVIDER=fake .venv/bin/pytest -q
```

- `tests/test_pipeline.py`：五阶流水线、严格分阶、反身推翻缺席、文档解析与**容错 EPUB 解析（含 XXE 防护与 DRM 检测）**。
- `tests/test_media_ingest.py`：YouTube / B 站（HTTP Range 防 567 & Cookies 解锁 412/AI 字幕）/ 小宇宙 / Apple Podcasts / 嵌入式音视频 / 本地音视频字幕解析、**全部 5 项 API 密钥与媒体 Cookies 只写弹窗权限/CSRF/0600 落盘验证**。
- `tests/test_longtext_tiers.py` & `tests/test_resilience.py`：Token 感知无损准入、超 1M 窗口分卷无损与原文按需回查、CLI 持久会话与断点续传/换模型接力。
- `tests/test_compare_and_rewrite.py` & `tests/test_rewrite_exports_and_versions.py` & `tests/test_export_docx.py`：多模型对比、三阶段全量深度改写、多版本删除与五格式（含 Word `.docx`）导出。
- `tests/test_access.py` & `tests/test_t92.py`：访客只读、可见性过滤、登录限流、CSRF 防护、原文库去重与网页设置白名单安全边界。
