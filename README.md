# 电商订单与售后助手

[English](README.en.md) · 中文

一个可以在本地运行的多 Agent 客服应用。客服主管（主控 Agent）直接面对客户，自己决定查什么、请哪位专家、要不要出单子，看到结果后可以改主意；记忆 Agent 同时在旁边留意客户的习惯。没有固定计划，也不靠关键词判断意图。

付款、退款和人工工单都先出一张单子，**客户点了按钮才执行**。金额、资格和订单归属由程序和数据库决定，不交给模型。

模型使用 DeepSeek，默认 `deepseek-flash`。客户用中文或英文提问，资料也只有中英文。

**所有订单、客户、支付和退款均为本地样例，不会产生真实扣款、退款或通知。**

## 1 目录与扩展

```text
app.py / api.py         Streamlit 与 FastAPI 入口，都调用 SupportService
ui/
  theme.css             全站颜色，只在这里定义
  style.css cards.py    运单、单子、气泡等样式与内容
  pages/                对话、我的偏好、资料库、使用指南
  components/           资料库、偏好、指南三个 HTML/JS 组件
  i18n.py               中英文界面文案
src/
  service.py            去重、按客户加锁、按钮办理、记忆学习、会话标题
  orchestrator.py       流程图：读事实 → 思考 ⇄ 并行动手 → 核对 → 收尾
  agents/
    lead.py             主控：角色说明、每轮附带的事实
    team.py             专家名单，新增专家只改这里
    desk.py             工具登记处，新增工具只改这里
    runner.py           所有 Agent 共用的运行方式
    memory_agent.py     从原话里找出偏好
    title.py            给会话起标题
  slips.py tools.py     单子与事务执行；订单归属、金额和退款资格
  preferences.py storage.py    偏好的格式与三种记忆的存储
  knowledge.py digest.py web.py    资料导入与检索、去掉重复套话、联网搜索
  verify.py context.py  核对金额与期限；历史长度与引用编号
  telemetry.py llm.py errors.py    观测、模型调用与故障分类
  backend/              数据表与样例订单
tests/ eval/ scripts/   离线测试、真实模型评估、资料导入与页面走查
knowledge/              清单、200 条政策与 200 件商品
```

**新增一位专家：** 在 `src/agents/team.py` 的 `EXPERTS` 加一项，写明角色、工具和什么时候请他。**新增一个工具：** 在 `src/agents/desk.py` 写参数类和执行函数，再登记一行。主控的说明、进度和界面名称都会自动带上。

给 Agent 看的长期约束在 [AGENTS.md](AGENTS.md)。实现细节见[项目深挖文档](docs/Ecommerce_Agent_Deep_Dive.docx)，历次改动见[优化成果](IMPROVE.md)，许可见 `LICENSE` 与 `NOTICE.md`。

## 2 能做什么

| 能力 | 当前实现 | 边界 |
| --- | --- | --- |
| **听懂随口说的话** | 笼统、改口、反悔、错别字、一句话几件事、中英混用，都结合整段对话和订单去理解 | 由模型判断，偶尔会理解错；错了也只是多出一张没生效的单子 |
| **查询与办理** | 每轮先读出本人全部订单。付款、退款、工单先出单子，等待时可以继续聊天，也可以让它撤掉 | 聊天里说“确认”不执行 |
| **规则与商品问答** | 规则去掉重复后整本带着，商品用本地 E5 编码、Qdrant 检索；同一句话的依据归为一个 ①，下方每个编号一排，点开看原文 | 没有 OCR、混合检索或重排序；资料里没有价格和库存 |
| **请专家帮忙** | 资料研究员、售后顾问、选购顾问，由主控按需请，可以同时几位 | 只有只读工具，最多 3 步；手里的事实够答时不请 |
| **资料以外的内容** | 需要时联网搜索，或用一般常识，并说明不是平台的说法 | 不代表平台承诺 |
| **记忆** | 短期、长期和上下文三种，可查看、修改、撤销 | 只影响怎么说话和选购建议，不能触发办理 |
| **核对** | 金额、期限和日期在依据里找不到时，让主控改一次 | 不能证明每句话都忠实 |
| **观测** | 每个 Agent、模型调用和工具的耗时、token 与结果 | 不保存对话内容；没有外部监控 |

客户之间的订单、会话和偏好相互隔离，但客户编号可以随意切换，**没有登录认证**。本项目不能直接处理真实客户的订单。

## 3 快速开始

需要 Python 3.11、Docker 和 DeepSeek API Key，支持 macOS 与 Linux。Windows 请在 WSL2 中运行（未完整实测）。

**第一次安装：**

```bash
cp .env.example .env          # 填入 DEEPSEEK_API_KEY；已有 .env 时直接编辑
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
docker compose up -d qdrant
python -m scripts.ingest_knowledge --root ./knowledge
python -m streamlit run app.py
```

导入命令会下载 E5 模型、生成向量并写入知识库，成功时输出 `{"documents": 400, "products": 200, "status": "ready"}`，**看到它再启动页面**。之后访问 `http://localhost:8501`，默认客户是 `customer_a`。

使用 uv 时，用 `uv venv --python 3.11` 和 `uv pip install --python .venv/bin/python -r requirements.txt` 代替创建环境与安装依赖两步。

**以后启动**，在项目目录里运行两条：

```bash
docker compose up -d qdrant                     # 已经在运行就不会重复启动
.venv/bin/python -m streamlit run app.py        # 不用先激活虚拟环境
```

改了源码，按 `Ctrl+C` 停止后重新运行第二条。更新代码后如果 `requirements.txt` 变了，先重装依赖；`knowledge/` 变了，先重新导入资料。

### 3.1 样例订单

5 位客户、100 笔订单（1001～1100），全部虚构。日期按“几天前”换算，运输中和待付款的总是最近的。

| 客户 | 是什么样的人 | 订单数 | 待付款 | 运输中 | 可申请退款 |
| --- | --- | --- | --- | --- | --- |
| `customer_a`（默认） | 上班族，独居养猫，常在家办公 | 30 | 1003 | 1002、1007、1092 | 20 笔 |
| `customer_b` | 大学生，宿舍限电，预算紧 | 15 | 1008 | 1010 | 12 笔 |
| `customer_c` | 宝妈，一家四口，常复购 | 28 | 1099 | 1093 | 23 笔 |
| `customer_d` | 装修工人，常跑工地 | 17 | 1100 | 1091、1094 | 12 笔 |
| `customer_e` | 退休教师，爱养花，买得少 | 10 | 无 | 1095 | 7 笔 |

想改样例，直接编辑 `src/backend/samples/` 里的两份 CSV，再按下一节重置。

### 3.2 重置数据

平时重启**什么都不用删**，重启和新建会话都不会重置订单。只有想回到初始状态时，才先停止页面和 API，再按下表删除 `data/` 里的内容。

**可以删：启动时会自动重建**

| 文件 | 里面是什么 | 删除后 |
| --- | --- | --- |
| `business.sqlite` | 订单、付款、退款、工单和聊天 | 恢复成 100 笔样例订单，聊天清空 |
| `customers.sqlite` | 五位客户的画像和改动记录 | 恢复成样例画像 |
| `memory.sqlite` | 三种记忆和会话标题 | 偏好和记忆清空 |
| `runs.sqlite` | 没处理完的请求的进度 | 未完成的请求不能再接着跑 |

想完全重来就四个一起删，连同同名的 `-wal`、`-shm`、`-journal` 文件。

**不要删：删了要重新导入，或重新下载模型**

| 内容 | 里面是什么 | 误删后怎么恢复 |
| --- | --- | --- |
| `knowledge.sqlite` | 资料全文和目录 | 重新导入资料 |
| `qdrant/` | 资料的向量索引 | 启动 Qdrant，再重新导入资料 |
| `models/` | E5 检索模型 | 重新导入资料，会自动下载模型 |

`knowledge.lock` 是空的锁文件，防止导入资料时页面同时在读，不用管。`knowledge/` 里的原始资料不在 `data/` 中，不受影响。

**从只有十笔订单的旧版本升级：** 订单多了几列，页面会提示“样例数据的格式更新了”。停止页面后运行 `rm -f data/business.sqlite*` 再启动即可；聊天会清空，偏好和资料库不受影响。

**旧版本留下的：** `checkpoints.sqlite` 已被 `runs.sqlite` 取代，停掉旧页面后可以删，新安装不会有这个文件。

## 4 试一试

空会话页有按能力分组的示例，点一下就发送；“使用指南”页可以看示范、按脚本验收，也能一键把话发到对话里。想按顺序体验，可以在全新数据上用 `customer_a` 依次输入：

| 输入 | 看什么 |
| --- | --- |
| 桌子能承多重 | 不反问型号，直接作答并附出处 |
| 我的快递都到哪了 | 不用写订单号，几笔订单合成一张清单 |
| 耳机只有一边响，怎么办 | 先给自查步骤，再说能不能退；不擅自出单子 |
| 有几笔想退 | 出一张可以勾选的单子，最近的在前 |
| 先问下，退货运费谁出 | 单子还在等，也能继续聊别的 |
| 算了，不退了 | 单子撤掉，什么都没有提交 |
| 把 1003 付了，付好再看看能不能退 | 选方式、点按钮后，接着回答后半句 |
| 以后都先说结论，别太长 | “我的偏好”里多出两项，可以修改和撤销 |
| 切换到 `customer_b`，问 1001 | 看不到其他客户的订单 |

更长的脚本见[使用说明](docs/usage_and_scenarios.md)。

## 5 配置

`.env` 至少需要 `DEEPSEEK_API_KEY`。其余配置都有默认值：

| 变量 | 默认值与用途 |
| --- | --- |
| `DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL` | `https://api.deepseek.com`、`deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`；业务、记忆、进度、资料目录与模型缓存 |
| `SUPPORT_AGENT_DB_URL` | 空；非空时只替换业务库 |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_HISTORY_TOKENS` | `2500`；带给模型的对话原文上限 |
| `SUPPORT_HABIT_DAYS` | `60`；习惯在多少天内累计才算数 |
| `SUPPORT_DISABLE` | 空；可填 `experts`、`memory`、`web`，用逗号分隔，用于对比或应急关闭 |

**`SUPPORT_DATA_DIR`、`SUPPORT_AGENT_DB_URL` 和 `SUPPORT_QDRANT_URL` 要在启动 Python 前导出为环境变量**，只改 `.env` 不能可靠地移动全部数据；导入和应用必须使用相同设置。Compose 的 `./data/qdrant` 卷需单独调整。

联网搜索复用同一密钥，调用 `/v1/tools/search`，单独计费；兼容 Chat Completions 的替代服务不一定支持。搜索词含有订单号、邮箱或电话时不发送。

## 6 Agent 怎样协作

```mermaid
flowchart TD
    U[客户消息] --> G[备好事实：全部订单、等按钮的单子、全部规则、用原话查到的商品]
    U -.同时.-> M[记忆 Agent]
    G --> L[主控 Agent：客服主管]
    L <-->|并行，可多次| T[工具：查资料 看商品 联网 出单子 撤单子]
    L <-->|按需，可同时几位| E[专家：资料研究员 售后顾问 选购顾问]
    E <--> T
    L --> C{金额 期限 日期有依据吗}
    C -->|没有，改一次| L
    C -->|有| O[回复：正文 运单 单子 引用]
    O --> B[客户点按钮]
    B -->|事务里再核对一次| D[(业务库)]
    B -->|还有交代过的事| L
    O -.之后.-> N[后台更新会话标题]
```

| 角色 | 什么时候运行 | 职责 |
| --- | --- | --- |
| 主控 Agent | 每轮 | 理解客户、决定怎么做、说出每一句话 |
| 资料研究员、售后顾问、选购顾问 | 主控觉得手里的事实不够时 | 独立多查几轮，把结论交给主控 |
| 记忆 Agent | 每轮，与主控同时 | 找出这句话里的偏好；生不生效由次数和规则决定 |
| 标题 | 回复之后，后台 | 按最近 10 轮概括出一行标题，不占客户等待时间 |
| 程序 | 始终 | 归属、金额、资格、去重、事务和数字核对 |

- **先备事实，多数一次答完。** 主控开口前就拿到订单现状、全部规则和相关商品，多数问题只调用一次模型。
- **看到结果可以改主意。** 主控最多思考 4 次，每次可以同时用几件工具或请几位专家，最后一次必须作答。
- **单子是唯一的办理入口。** 模型只能出单子。点按钮时，程序在同一事务里重新核对归属、金额和资格再执行；重复点击只返回已有结果。退款要求本人订单、已付款、有余额、没有已有退款，且状态为已下单或已签收。
- **部分失败。** 资料库或联网断开时，用其余事实作答并说明缺了什么。模型不可用时仍给出订单现状，可以重试（从断点继续）、放弃，或直接发新消息。
- **上限与并发。** 每轮最多 16 次模型调用，超过 90 秒不再发起新的调用。同一客户的请求依次处理，不同客户互不等待。

## 7 资料库

### 7.1 怎样找到答案

随项目提供 200 条虚构政策和 200 件商品。E5 Small 在本机生成向量，Qdrant 检索片段，SQLite 保存全文、目录和别名。

- **规则整本带着。** 200 条政策里大部分是重复的套话，程序按重复情况自动去掉后只剩约 3100 token，直接放在提示词最前面，由模型服务缓存。一件事常牵涉好几条规则，这样不会漏，也不用反复查。规则多到超过 6000 token 时，自动改为检索。
- **商品按意思检索。** 每轮用客户原话查一遍，命中后给出整个品类的规格，所以客户不用说型号。主控觉得不够时再看别的品类。
- **引用：** 模型在句子后标资料编号，程序核对编号真实存在，再归成 ① ②。同一句话的几份资料算一个编号。
- **语言：** 中英文问题共用同一份资料，跨语言检索仍可能漏掉内容。

### 7.2 资料没有的内容

资料没有写就照实说。一般常识能帮上忙时，主控可以联网搜索或直接说明常识，并讲清这是一般情况、不是平台的说法。价格、库存、物流位置和预计送达时间系统里没有，不猜。

### 7.3 导入自己的资料

支持 UTF-8 TXT、Markdown、文字型 PDF 和 DOCX。把文件放进一个目录，并编写 `manifest.json`，路径相对该目录：

```json
{
  "products": [
    {"id": "MY-001", "name": "我的无线耳机", "model": "MY-H01", "aliases": ["Wireless Headphones"]}
  ],
  "documents": [
    {"id": "MY-POL-001", "file": "policies/returns.md", "title": "退货期限与例外", "kind": "policy", "category": "退货", "version": "1"},
    {"id": "MY-DOC-001", "file": "products/headphones.md", "title": "我的无线耳机说明", "kind": "product", "category": "耳机", "version": "1", "product_id": "MY-001"}
  ]
}
```

要与订单关联，把订单中的商品名登记为别名。停止页面和 API、保持 Qdrant 运行，然后导入并重启：

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**清单表示整套知识库，不是追加列表：** 没有登记的旧文档会从索引中移除，原始文件不受影响。修改原文后要重新导入，未变化的文件会跳过编码。写入索引时失败会停止检索，修复后重新导入即可。命中的片段会发给在线 DeepSeek 组织回答。

## 8 偏好与记忆

| 记忆 | 是什么 | 多久有效 |
| --- | --- | --- |
| **短期** | 客户明确说的“这一次怎么回答我”，以及还没满三次的习惯 | 前者只在本次会话；后者 60 天内累计 |
| **长期** | 已经生效、以后每次都用的偏好 | 一直，直到修改或忘记 |
| **上下文** | 本次会话里的订单、已办事项和对话 | 本次会话；可一键清空 |
| **人物画像** | 客户是什么样的人，只在推荐商品时参考 | 一直，随对话更新；可修改、可撤销 |

可以记住：回答详略、回复语言、表情符号、内容组织、语气、关注品类、常选品牌、购物预算、联系方式，以及一段不超过 150 字的自定义风格。

**人物画像**有 11 个方面：性别、年龄、地区、身份、家庭、居住、兴趣、日常场景、消费水平、看重什么、决策习惯。

- **随对话更新：** 客户说“我搬到上海了”，记忆 Agent 会摘出原话并更新对应的一项，仍然成立的内容保留。回复下方会提示改了什么。
- **只记亲口说的本人情况：** 临时安排、假设、替别人买的，以及从购物记录推测出来的都不写进画像。电话、住址、证件、收入、健康和信仰不记。
- **单独存放：** 画像在 `customers.sqlite`，姓名不发给模型。最近买什么、多久买一次、花多少，从订单现算，不重复存。

**用哪种语言回答：** 默认跟界面一致，中文界面里说“Hey”也用中文答。在偏好页选了语言，或在对话里说“用英文回答”，之后就一直用那种语言，偏好页的开关会跟着变；说明“只这一次”的只管本次会话。

- **怎样变成长期：** 明说“记住”“以后都这样”立即生效；只是提到平时的喜好，三次不同的消息说到同一个意思才转正。也可以在页面上点“现在就记住”。
- **意思由模型归一，规则由程序执行。** 记忆 Agent 判断是哪一项、什么意思，并且必须摘出原话；次数、时间和冲突由程序处理。
- **冲突：** 这次说的优先于长期的。客户亲口定下的设置不会被习惯悄悄改掉，只提示他自己决定。
- **不会记的：** 替别人说的、对商品的描述、一时的情绪和具体办事要求。
- **失败不影响回复。** 没学成的消息由后台补学，同一条只计一次。

“我的偏好”页上半部分是设置（开关、多选、预算滑块、自定义风格），改完立即生效；下半部分是记忆面板，能看到每条的原话、累计进度和最近变更，都可以修改和撤销。

对话历史带最近 10 轮原文，超出 `SUPPORT_HISTORY_TOKENS` 时从最早的开始省略；更早的只留客户说过的话的开头。

| 文件 | 内容 |
| --- | --- |
| `business.sqlite` | 订单、支付、退款、工单、对话、单子和观测记录 |
| `memory.sqlite` | 长期设置、短期记忆、变更记录、补学队列和会话标题 |
| `customers.sqlite` | 人物画像和每次改动的原话 |
| `runs.sqlite` | 正在处理的请求的进度，完成后自动删除 |
| `knowledge.sqlite` | 文档全文、商品别名和索引状态；向量在 `qdrant/` |

## 9 API

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
curl -X POST http://127.0.0.1:8000/chat -H 'Content-Type: application/json' \
  -d '{"user_id":"customer_a","session_id":"case_api","request_id":"query_001","message":"查询订单1002的物流"}'
```

请求模型见 `/docs`。

| 接口 | 用途 |
| --- | --- |
| `POST /chat`、`GET /requests/{id}` | 发起聊天；读取原请求 |
| `POST /requests/{id}/retry` | 从断点继续一条失败的请求 |
| `POST /slips/{id}/decide` | 确认或取消一张单子，等同于页面上的按钮 |
| `GET /users/{user}/sessions` | 最近会话与标题 |
| `GET /users/{user}/memory`，`PUT`、`DELETE /…/{key}` | 读取三种记忆；设置、忘记一项长期偏好 |
| `POST`、`DELETE /users/{user}/notes/{id}…` | 把短期记忆现在转为长期（`/keep`），或删掉 |
| `POST /users/{user}/events/{id}/undo` | 撤销一次变更 |
| `GET /requests/{id}/metrics`、`GET /metrics/summary` | 单次请求与汇总观测 |
| `GET /knowledge/documents`、`/{document_id}` | 浏览资料与原文 |

- 新消息用新的 `request_id`，重试用原编号；去重范围是客户加请求编号。消息最多 2000 字符。
- 付款单要在 `decide` 里带 `method`，退款选单要带 `order_ids`。
- 请求体错误 422，编号冲突 409，内容不合法 400。模型不可用时仍返回 200，`status` 为 `failed`，`retryable` 为真。业务拒绝也返回 200，应检查单子的 `status` 和 `result`。

## 10 测试与评估

```bash
python -m pytest -q                    # 离线回归，不需要密钥
python -m scripts.check_ui             # 离线走查四个页面与付款、退款
# 模拟客户：由模型扮演不同的人自由对话，再由更强的模型评审
python eval/simulate.py people --count 32 --seed 7 --out /tmp/people.json
python eval/simulate.py run --people /tmp/people.json --report /tmp/result.json --jobs 6
# 固定题集，只当警报
python eval/run_quality.py --jobs 4 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

`eval/` 下的命令调用真实模型并产生费用，需要先启动 Qdrant 并导入资料。每位客户、每个场景都用独立的临时业务库，不改动 `data/`。

| 评估 | 看什么 |
| --- | --- |
| `simulate.py` | 主要依据。没有标准答案；`--code-root` 可以让同一批客户分别和两份代码对话 |
| `quality_scenarios.json` | 79 组：指代、否定、多意图、权限、资金流程、记忆、资料问答、故障、长对话 |
| `broad_scenarios.json`、`unseen_scenarios.json` | 50 组笼统说法与资料外问题；24 组换了说法的场景 |
| `memory_cases.json` | 64 条偏好标注 |

题集只检查客户看得到的结果和数据库，不检查中间用了哪些工具。评估成绩和已知问题见[验证记录](eval/results/README.md)。

## 11 部署

当前代码适合本地或受控演示。公开服务还需要登录认证、HTTPS、备份和日志策略。

`compose.yaml` 只启动 Qdrant；`Dockerfile` 只构建应用，不启动 Qdrant，也不导入资料。应用容器需要共享已初始化的数据目录，并通过 Docker 网络访问 Qdrant（完整容器流程尚未验证）：

```bash
docker build -t ecommerce-support-agent .
docker run --rm --network ecommerce-support-agent_default \
  -p 127.0.0.1:8501:8501 --env-file .env \
  -e SUPPORT_DATA_DIR=/app/data -e SUPPORT_AGENT_DB_URL= \
  -e SUPPORT_QDRANT_URL=http://qdrant:6333 \
  -v "$PWD/data:/app/data" ecommerce-support-agent
```

托管平台需要支持长运行的 Python 和持久卷。客户锁只在一个进程内有效，多实例要先改用共享数据库和并发控制；PostgreSQL 尚未适配。Vercel 不能直接运行 Streamlit。

## 12 已知不足与下一步

- **身份与资金：** 接入登录认证；真实支付需要供应商幂等键、回调验签和对账。
- **检索质量：** 政策正文重复段落多，各条向量很相似。可以先试只编码标题和规定，再考虑混合召回与重排序。
- **记忆：** 同义说法能否归到一起、能否识别出来取决于模型。数据留存治理需另定范围。
- **评估：** 客户由模型扮演，评审也是模型，都不代表真实流量；回答是否得体仍需人工抽查。
- **联网内容：** 只用搜索摘要，没有核对网页全文，也不保证来源权威。
- **部署：** 完整容器流程、原生 Windows 和多实例都没有验证。

## 13 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 依赖导入失败 | 用 `python -c "import sys; print(sys.executable)"` 确认是当前 `.venv` |
| 资料库未导入完成 | 停止应用，启动 Qdrant，重新导入 |
| 导入提示先停止应用 | 应用占用了文件锁；停止页面和 API，不要删除锁文件 |
| 改了资料但回答没变 | 重新导入，并确认导入和应用使用同一数据目录 |
| 改了 `.env` 但数据仍在旧目录 | 数据配置要在启动 Python 前导出，见第 5 节 |
| 在线请求或联网搜索失败 | 检查密钥、余额、模型名和网络 |
| 出现“重试”“放弃” | 这句话没处理完；重试会从断点继续，也可以直接发新消息 |
| 支付后订单仍为 `placed` | 订单进度与付款状态是两个字段，`placed` 表示尚未发货 |
| 习惯一直停在短期记忆 | 点“现在就记住”，或在对话里说“请记住……” |
| 改了源码，页面报错或颜色不对 | 重启页面；运行中的进程不会加载新代码 |
| SQLite locked | 只运行一个实例 |
| Qdrant 版本警告 | 客户端 1.20.0 与服务端 1.16.2 有差距，本地读写正常，尚未对齐 |
