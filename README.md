# 五阶反身阅读器 · Reflexive Reader

上传一本电子书、一篇论文、一篇文章或一段观点，程序会：

1. **零阶 · 体裁**：识别媒介、Adler 大类、体裁（可多选加权），给出文本在一至四阶上的**运作强度画像**，并为每一阶制定分析计划；
2. **一阶 · 证明**：重建词义、命题、论证链，按 Adler 四种批评检验，设计可证伪的检验；
3. **二阶 · 生成**：重建状态变量、生成规则、因果链接与反馈回路，自动绘制因果回路图，做情景推演；
4. **三阶 · 学习**：找出需要学习的参数/规则/结构，设计“预测 → 误差 → 更新”的元规则与自适应策略；
5. **四阶 · 反身**：审计隐含目标、替代目标、定义权、观察者效应，**并审计本次分析自身的零至三阶，下达修订指令**；
6. **回写迭代**：从被指令的最低阶起向上重跑，再由四阶复审，直到收敛 / 只剩次要建议 / 达到轮数上限；
7. **跨阶综合**：五阶矩阵、跨阶洞见、阶间张力、迭代演化史、重读问题。

> 阶次的定义原则是**不变量上移**：每升一阶，上一阶被固定的东西变成可修订的。
> 体裁是横轴，阶次是纵轴——任何体裁都能在任一阶上被分析，但文本自身的运作强度不同。

## 快速开始

```bash
sudo apt install -y python3 python3-venv python3-pip   # Ubuntu 22.04+（需 Python 3.10+）
./run.sh                    # 首次运行生成 .env → 选服务商并填密钥 → 再次 ./run.sh
.venv/bin/python -m app.check   # 自检 API 连通性（会做一次真实的结构化输出调用）
# 打开 http://localhost:8000
```

服务器长期部署（systemd + Nginx + HTTPS）见 **[DEPLOY_UBUNTU.md](DEPLOY_UBUNTU.md)**。

## 访问权限：访客浏览，管理员剖析

网址可以直接分享给别人看，又不会让别人消耗你的 API / 订阅额度：

| 身份 | 怎么进入 | 能做什么 |
|---|---|---|
| **访客** | 打开网址即可，无需登录 | 浏览资料库中**已完成且访客可见**的记录；导出 Markdown / JSON / HTML / PDF（导出只读已存的结果，**不调用模型、不耗 token**） |
| **管理员** | 侧栏底部“管理员登录” | 上传文件 / 网址 / 粘贴、选服务商与模型、开始五阶剖析、重跑、取消、删除、导入、整理资料库，设置记录“访客可见 / 仅管理员可见”（可批量） |

- **不开放注册、不用数据库**。管理员账号来自 `.env` 的 `APP_USER` / `APP_PASSWORD`，或命令行（保存在数据目录 `users.json`，密码为 scrypt 哈希）：

  ```bash
  .venv/bin/python -m app.users add 张三        # 新增管理员（交互输入两次密码）
  .venv/bin/python -m app.users passwd 张三     # 改密码（该账号的旧登录立即失效）
  .venv/bin/python -m app.users list | del 张三 | logout-all
  .venv/bin/python -m app.users hash            # 生成 scrypt 哈希，可直接填进 APP_PASSWORD
  ```

- **一个管理员都没配置时**，只有本机（`127.0.0.1`）访问拥有管理权限，从其他电脑打开的人都是访客。
- 登录状态保存在签名 Cookie（HttpOnly、SameSite=Lax，HTTPS 下自动加 Secure）；同一 IP 登录失败过多会暂停登录；跨站提交一律拒绝。
- `PUBLIC_ACCESS=0`：整站私有，未登录只能看到登录页。`PUBLIC_SOURCE_TEXT=0`（默认）：访客看不到上传的原文（含开头摘录），导出的 JSON / HTML 也不附原文。
- `DEFAULT_VISIBILITY=public|private`：未单独设置过的记录（包括升级前的旧记录）对访客是否可见。内置示例总是可见。
- 访客的服务端 PDF 导出按 IP 限流（`GUEST_PDF_PER_HOUR`，默认每小时 10 次；超出后仍可用浏览器“打印 → 另存为 PDF”）。

全部选项见 [.env.example](.env.example) 第 3 步。

## 网页设置：常改的参数不用再改 .env、不用重启

管理员登录后，侧栏底部“⚙ 设置”（地址 `#settings`）可在线修改**白名单内**的运行参数，保存后**立即生效**（对之后新开始的剖析生效），
保存在数据目录的 `settings.json`（权限 600），升级程序不会丢失；网页上改过的项优先于 `.env`，每项可一键“恢复”到 `.env` / 默认值。

| 可在网页修改 | 只能改 `.env` 并重启（网页只读展示） |
|---|---|
| 默认服务商、菜单中可选的服务商（`LLM_PROVIDERS`）、各家默认模型与候选模型 | API 密钥（只显示“已设置 / 未设置”）：网页可改 = 管理员登录被盗就可能被替换或套取 |
| 推理强度（OpenAI / Gemini / OpenRouter） | 接口地址 `*_BASE_URL`：改成别人的服务器，密钥会随请求发过去 |
| 反身轮数默认值、输出语言、严格分阶、长文阈值与分块、输出上限、超时、模型状态阈值 | CLI 路径 / 追加参数 / 工作目录：等于从网页在服务器上执行命令 |
| `PUBLIC_ACCESS`、`PUBLIC_SOURCE_TEXT`、`DEFAULT_VISIBILITY`、`GUEST_PDF_PER_HOUR`、`PDF_ENGINE` | 数据目录、签名密钥、管理员账号、Cookie / 反向代理、上传上限（需与 Nginx 同步）、并发数（启动时确定） |

服务商本身（密钥、CLI 登录）仍需先在 `.env` / 服务器上配置好；网页只决定“用哪个、菜单里列哪些、参数多少”。
模型名只允许字母、数字和 `. _ : / @ + -`，且不能以 `-` 开头（避免被 CLI 当作参数）。

## 支持的模型服务商

在 `.env` 中设置 `LLM_PROVIDER`（留空则按已填写的密钥自动选择）：

| LLM_PROVIDER | 需要的变量 | 默认模型 | 结构化输出方式 |
|---|---|---|---|
| `gemini` | `GEMINI_API_KEY` | `gemini-4-argon` | generateContent + `responseJsonSchema` |
| `openai` | `OPENAI_API_KEY` | `gpt-6.1-sol` | 官方：Responses API + 强制函数调用 |
| `openai` + `OPENAI_BASE_URL` | 对方平台的密钥 | 自填 | 兼容接口：Chat Completions 工具调用 → JSON 模式 → 提示词 JSON 自动降级 |
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-opus-5-5` | Messages API + 强制 tool_use + prompt caching |
| `openrouter` | `OPENROUTER_API_KEY` | `anthropic/claude-sonnet-5.5` | Chat Completions 强制工具调用 + `cache_control` 缓存断点 + 粘性路由 |
| `claude_cli` | 无需密钥：本机已登录 Claude Code（Pro/Max 订阅） | CLI 默认 | `claude -p --json-schema`（`structured_output`） |
| `codex_cli` | 无需密钥：本机已登录 Codex CLI（ChatGPT Plus/Pro 订阅） | CLI 默认 | `codex exec --output-schema`（严格 Schema） |
| `agy_cli` | 无需密钥：本机已登录 Antigravity CLI（Google AI Pro/Ultra 订阅） | CLI 默认 | `agy --input-format stream-json --json-schema` |
| `gemini_cli` | Gemini CLI（个人账号登录已于 2026-06-18 停用，仅 API 密钥 / 企业版许可） | CLI 默认 | 提示词 JSON |
| `gemini_api_cli` | `GEMINI_API_KEY` + 本机装有 Google 的 **Gemini API CLI**（`gemini-api`）。**按 API 用量计费，不是订阅** | CLI 默认（`gemini-4-hydrogen`） | `gemini-api generate --body @…`：Interactions API + `response_format.schema` |
| `fake` | — | — | 离线假数据，仅测流程 |

OpenAI 兼容接口可接 DeepSeek、通义千问、Kimi、本机 Ollama / vLLM 等，示例见 [`.env.example`](.env.example)。
OpenRouter 用一个密钥即可切换 Claude / GPT / Gemini（模型名如 `google/gemini-4-argon`），token 单价与官方一致，另收充值手续费。

`*_cli` 订阅模式：程序在空临时目录中以子进程调用 CLI，原文经 stdin 传入，默认移除 API 密钥环境变量以确保走订阅额度；
原生 Schema 不可用时自动退回“提示词 JSON + 修复重试”。**仅限本人在自己机器上使用**，配置见 [DEPLOY_UBUNTU.md](DEPLOY_UBUNTU.md) 1.7（选订阅）与第 5 步（以普通用户安装、登录 CLI）。

`gemini_api_cli`（Google 2026-10 发布的 `gemini-api`）是另一类：它用 **API 密钥**认证、按用量计费，**不消耗 Google AI Pro/Ultra 订阅额度**，
所以程序会保留（而不是移除）`GEMINI_API_KEY`。它和 `gemini` 直连用同一个密钥、同一套价格、**同一套地区政策**（看发起请求的机器所在地区；
中国大陆、香港、澳门不在 Google 的可用地区名单内），区别只是多经过一层官方 CLI、走新的 Interactions API。
三条 Google 路线（`gemini` / `gemini_api_cli` / `agy_cli`）怎么选、各自的地区限制，见 [DEPLOY_UBUNTU.md](DEPLOY_UBUNTU.md) 1.8。

未配置密钥时仍可浏览内置示例“城市交通拥堵”（`examples/`），查看完整报告结构。

支持输入：PDF · EPUB · DOCX · TXT · Markdown · HTML 文件、网页 URL、直接粘贴文本。
扫描版 PDF 需要先 OCR。

### 在网页上切换服务商与模型

左侧表单的“服务商 / 模型”是两个下拉菜单：

- `LLM_PROVIDERS=claude_cli,gemini,openrouter`：列出可切换的服务商（第一个为默认）。留空时自动列出已填密钥的 API 服务商；
  `*_cli`（订阅 CLI 与 `gemini_api_cli`）**只有显式写进来**才会出现在菜单里。未配置好的显示为灰色“（未就绪）”。
- `GEMINI_MODELS=…`、`OPENROUTER_MODELS=…`、`CLAUDE_CLI_MODELS=default,opus,sonnet` 等：每家的候选模型；留空用内置常见型号。
  菜单末尾的“自定义…”可临时输入任意模型名。浏览器会记住你上次的选择。
- `.venv/bin/python -m app.check --all` 逐个自检菜单里的全部服务商。

### 模型状态（按需检测，不重不漏）

表单里显示所选模型的状态标签，“全部模型 →”打开状态面板，可逐个或一次检测全部。检测会**真实调用一次**模型（极小的结构化输出任务，不重试），
因此**从不自动运行**；“未配置”无需调用即可确定。每次检测必定落在、且只落在下表一个标签上（判定顺序：已确知类型 → 状态码+关键词特例 → 纯状态码 → 关键词 → 未知）：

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

表单中“＋ 同时用其他模型剖析（对比）”，或报告页“用其他模型重新剖析”（复用原文库里的原文，不必重新上传），每个模型生成一条**独立记录**，
按**原文指纹**（规范化全文的 SHA-256 前 16 位）自动归为一组，在“⇆ 对比”视图中并排比较：模型卡片（状态、耗时、令牌/费用、迭代轮数）、
一致与分歧、阶次结构判定、五阶在场与强度矩阵、各阶要点与综合摘要并排。

不用“版本迭代”表达，是因为不同模型的剖析是**相互独立的平行观察**：没有先后、没有修订关系；“版本”在本程序里专指同一次剖析内部、
由第四阶反身审计回写形成的修订（时间轴）。混用会伪造出一条并不存在的进化线，也会让“共识更可靠、分歧需回原文核对”这一最有价值的信息消失。

### 严格分阶：原文没有的阶次，直接说没有

零阶为一至四阶各给出**原文在场判定**（显性 / 隐性 / 缺席 + 判定依据 + 原文引文），并给出“阶次结构判定”（如“一阶为主；二阶隐性；三阶缺席”）。
开启严格分阶（默认，`STRICT_ORDERS=1`，表单可逐次切换）时：

- 判为**缺席**的一至三阶**不调用模型**，报告中显示“○ 原文缺席”卡片与判定依据，不为五阶齐全而强行补写；
- 第四阶总会运行（它审计的是分析本身），若在原文中找到可定位的依据，可**推翻缺席判定**并补做该阶；
- 各阶输出分两层：原文本身的内容，与分析者超出原文的重建 / 建议（单列为“分析者扩展 · 非原文”）。

## 探索：从畅销书单与论文热榜挑选内容

上传区的 **「探索」** 打开一个榜单页（仅管理员），挑一本书或一篇论文，一键填入左侧表单：

| 来源 | 说明 | 选用后 |
|---|---|---|
| 纽约时报畅销书 | 官方 Books API，9 个常用榜单；需要 `NYT_API_KEY`（[developer.nytimes.com](https://developer.nytimes.com) 免费申请，可在“网页设置”弹窗填写、立即生效） | 上传电子书 / 以简介剖析 |
| Amazon 畅销书 | 总榜、Kindle、商业、科学、历史；Amazon 没有公开接口，解析公开网页，被反爬拦截时提示并退回缓存 | 上传电子书 / 以简介剖析 |
| Open Library 热门 | 今日 / 本周 / 本月 / 今年，公开接口无需密钥 | 上传电子书 |
| Hugging Face 热门论文 | 每日论文按社区点赞排序（最新一期 / 近 7 天） | 剖析全文（arXiv PDF 网址）/ 只剖析摘要 |
| arXiv 最新论文 | 9 个领域按提交时间倒序 | 剖析全文 / 只剖析摘要 |

畅销书一般没有可合法获取的全文：请上传自己持有的电子书，或先用简介做一次轻量剖析。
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
  jobs/<记录ID>.json   完整报告（每条一个文件）
  sources/<指纹>.txt   原文库：按原文指纹去重保存，同一原文的多条记录（多模型对比）共用一份；没有记录再用时自动清理
  index.json           摘要索引（可删，自动重建）
  users.json           命令行添加的管理员（scrypt 哈希）
  secret.key           登录 Cookie 签名密钥（自动生成）
  settings.json        网页设置
  health.json          模型状态检测结果
```

换服务器：网页“备份全部（ZIP）”/ `python -m app.library export` 只含记录与原文；整个数据目录打包（`tar`）则连账号、设置一起迁移。
旧版本逐条保存的 `jobs/<记录ID>.txt` 原文照常可读，无需迁移。

**原文与“重新剖析”**：重新剖析需要原文。记录缺原文时（例如从不含原文的 Markdown 导入），报告页“用其他模型重新剖析”会先请你**补全原文**
（上传原文件或粘贴；与记录的原文指纹不一致时会提示确认），补全后同一原文的其它记录也能直接用。
导入时如果同一条记录已在库中但缺原文、而导入文件带原文（如先导入 Markdown、再导入 JSON），会自动补全，导入结果会列出补全与仍缺原文的条数。

**整理与查找**（侧栏“资料库 →”或地址 `#library`）：

- **自动分面**（来自零阶识别，无需手工）：体裁、学科、格式（EPUB/PDF/DOCX/Markdown/HTML/网址/粘贴…）、主导阶次、领域、Adler 大类、服务商·模型、状态、月份；每项带计数，多选即筛选。
- **手动整理**：报告页“整理”可设置显示标题、**书架**（用 `/` 分级，如 `哲学/认识论`）、**标签**（有基于零阶的建议标签）、**备注**、**收藏**。
- **搜索语法**：关键词全文匹配，另支持 `作者:`、`标签:`、`书架:`、`格式:`、`体裁:`、`领域:`、`模型:`、`备注:` 字段限定，`-词` 排除，引号包短语。例：`标签:拥堵 格式:pdf -示例`。
- 排序（创建/更新/标题/作者/篇幅）、分组（书架/体裁/格式/主导阶次/月份）、批量（收藏、移到书架、加/去标签、导出、删除）。
- 摘要索引缓存在 `index.json`，完整报告按需加载，数千条记录也能秒开。

**导入 / 导出**：

| 文件 | 内容 | 能否重新导入 |
|---|---|---|
| 报告页“导出 JSON” | 完整记录 + 原文（访客导出时仅在 `PUBLIC_SOURCE_TEXT=1` 时含原文） | ✓ |
| 报告页“导出 Markdown” | 可读报告，文末内嵌数据块；管理员导出时数据块附带压缩的原文 | ✓（含原文的导入后可直接重新剖析；旧版本导出的 Markdown 无数据块，不能还原） |
| 报告页“导出 HTML” | 单文件、离线可读：内联样式、已渲染的图表（SVG）、目录、可选原文/历史版本/迭代时间线/运行日志；文末内嵌数据块 | ✓（勾选“附带原文”时导入后还能重新剖析） |
| 报告页“导出 PDF” | 与 HTML 相同的内容，A4 排版、页眉页码、书签 | ✗（阅读/归档用） |
| 资料库“备份全部 / 导出所选”（ZIP） | 多条记录 + 原文 + manifest | ✓ |
| 旧版本 `data/jobs` 目录（打包成 ZIP 或用命令行） | 旧记录 | ✓ |

PDF 由服务端无头 Chromium 生成（可选依赖：`pip install -r requirements-pdf.txt && python -m playwright install --with-deps chromium`，
中文字体 `sudo apt install -y fonts-noto-cjk`）；没装时网页自动改用浏览器“打印 → 另存为 PDF”，内容与版式由同一份打印样式表保证。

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

## 扩展框架

所有阶次都在 [`app/orders.py`](app/orders.py) 中**声明式定义**：不变量、变量、核心问题、JSON Schema、分析指令。
编排器 [`app/pipeline.py`](app/pipeline.py) 只依赖 `Order` 接口；前端用通用渲染器按字段结构自动排版（新字段只需在 [`app/labels.py`](app/labels.py) 补中文标签）。
因此可以：

- 修改某一阶的结构（例如给一阶加“统计功效”字段）；
- 改写标定案例或增加领域专用指令；
- 新增阶次或替换四阶的审计规则。

## 成本与长文

- 原文始终放在请求的**固定前缀**里：Claude 显式启用 prompt caching；OpenAI（附 `prompt_cache_key`）、Gemini、DeepSeek 等走各自的自动前缀缓存。同一文档在 5 个阶次 × 多轮迭代中重复读取时，大部分按缓存价计费。
- 超过 `MAX_DIRECT_CHARS`（默认 24 万字符）的长书会先分块做“面向五阶”的结构化笔记，再进入分析。
- 一次完整分析约 7~15 次模型调用（视迭代轮数而定）；用量显示在任务 JSON 的 `usage` 字段。

## 目录

```
app/
  config.py      配置（.env）
  runtime.py     网页设置：白名单参数的校验、保存（数据目录/settings.json）与热生效
  ingest.py      各格式解析 → Document
  orders.py      五阶框架定义（schema + 指令）
  pipeline.py    编排与反身回写循环
  llm.py         多服务商客户端：Anthropic / OpenAI Responses / OpenAI 兼容 Chat（含 OpenRouter）/ Gemini / 离线假模型
  cli_llm.py     命令行后端（子进程调用）：订阅 CLI（Claude Code / Codex CLI / Antigravity CLI / Gemini CLI）与 API 密钥 CLI（Gemini API CLI）
  check.py       部署自检（--all 检查菜单中全部服务商；CLI 模式会检查路径、版本、登录状态；PDF 引擎与中文字体）
  health.py      模型状态：失败分类（不重不漏的状态标签）与按需探针
  runner.py      任务调度（并发上限；同一命令行后端串行）
  export_pdf.py  PDF 导出（无头 Chromium；禁用脚本、拦截网络）
  store.py       记录存储（数据目录/jobs/*.json + sources/ 原文库 + index.json 摘要索引；旧目录自动迁移）
  explore.py     探索：纽约时报 / Amazon / Open Library 书单与 Hugging Face / arXiv 论文榜（缓存与降级）
  library.py     资料库：整理元数据、摘要、导入/导出（JSON / ZIP / Markdown 数据块）与命令行
  report_md.py   Markdown 导出（含 Mermaid 因果回路图）
  auth.py        访问权限：访客/管理员、scrypt 密码、签名 Cookie、登录限流、跨站提交检查
  users.py       管理员账号命令行（python -m app.users add / passwd / del / list / hash / logout-all）
  main.py        FastAPI 接口
static/          前端（原生 HTML/CSS/JS）
examples/        内置示例：城市交通拥堵
tests/           离线测试（LLM_PROVIDER=fake；各服务商请求/解析用模拟 HTTP 测试，CLI 后端用假可执行文件测试）
```

## 测试

```bash
LLM_PROVIDER=fake .venv/bin/pytest -q
```

权限相关的测试在 `tests/test_access.py`：访客只读与可见性过滤、原文不公开、整站私有、无管理员时仅本机可管理、登录 / 改密码使旧登录失效、
登录失败限流、跨站提交拒绝、访客 PDF 限流、批量设置可见性等。
原文库与网页设置的测试在 `tests/test_t92.py`：原文去重与清理、导入时补全原文、补全原文接口（指纹校验）、Markdown 附带原文后可重新剖析、
设置白名单（密钥 / 接口地址 / CLI 路径不可改）、校验、持久化与恢复、立即生效、权限与跨站拒绝。
