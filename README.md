# 电商订单与售后助手

[English](README.en.md) · 中文

一个可以在本地运行的多 Agent 客服应用。客服主管（主控 Agent）直接面对客户，自己决定查什么、请哪位专家、要不要出单子，看到结果后可以改主意；没有固定计划，也不靠关键词判断意图。记忆 Agent 同时在旁边留意客户的习惯和近况。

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
    memory_agent.py     从原话里找出偏好和本人情况
    title.py            给会话起标题
  customers.py          人物画像的存储，从订单算购物习惯
  slips.py tools.py     单子与事务执行；订单归属、金额和退款资格
  preferences.py storage.py    偏好的格式与三种记忆的存储
  knowledge.py digest.py web.py    资料导入与检索、去掉重复套话、联网搜索
  verify.py context.py  核对金额与期限；历史长度与引用编号
  telemetry.py llm.py errors.py    观测、模型调用与故障分类
  backend/              数据表、样例订单与样例画像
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
| **按人推荐** | 对照真实规格推荐，依次参考这次的需求、定下的偏好、最近的购物习惯和人物画像 | 替别人买时不套用本人画像 |
| **请专家帮忙** | 资料研究员、售后顾问、选购顾问，由主控按需请，可以同时几位 | 只有只读工具，最多 3 步；手里的事实够答时不请 |
| **资料以外的内容** | 需要时联网搜索，或用一般常识，并说明不是平台的说法 | 不代表平台承诺 |
| **记忆与画像** | 短期、长期、上下文三种记忆，加上随对话更新的人物画像；都能查看、修改、撤销 | 只影响怎么说话和选购建议，不能触发办理 |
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

导入命令会下载 E5 模型、生成向量并写入知识库，成功时输出 `{"documents": 400, "products": 200, "status": "ready"}`，**看到它再启动页面**。之后访问 `http://localhost:8501`。怎么用、有哪些可以照着试的话，见[使用说明](docs/usage_and_scenarios.md)。

**以后启动**，在项目目录里运行两条：

```bash
docker compose up -d qdrant                     # 已经在运行就不会重复启动
.venv/bin/python -m streamlit run app.py        # 不用先激活虚拟环境
```

改了源码要重启页面，改了 `knowledge/` 要重新导入资料。

### 3.1 样例订单

5 位客户、100 笔订单（1001～1100），全部虚构。日期按“几天前”换算，运输中和待付款的总是最近的。

| 客户 | 是什么样的人 | 订单数 | 待付款 | 运输中 | 可申请退款 |
| --- | --- | --- | --- | --- | --- |
| `customer_a`（默认） | 上班族，独居养猫，常在家办公 | 30 | 1003 | 1002、1007、1092 | 20 笔 |
| `customer_b` | 大学生，宿舍限电，预算紧 | 15 | 1008 | 1010 | 12 笔 |
| `customer_c` | 宝妈，一家四口，常复购 | 28 | 1099 | 1093 | 23 笔 |
| `customer_d` | 装修工人，常跑工地 | 17 | 1100 | 1091、1094 | 12 笔 |
| `customer_e` | 退休教师，爱养花，买得少 | 10 | 无 | 1095 | 7 笔 |

订单和画像写在 `src/backend/samples/` 的两份 CSV 里，改完按下一节重置。

### 3.2 数据文件与重置

平时重启什么都不用删。想回到初始状态，先停止页面和 API，再删掉 `data/` 里对应的文件（连同同名的 `-wal`、`-shm`、`-journal`）。

| 文件 | 内容 | 能不能删 |
| --- | --- | --- |
| `business.sqlite` | 订单、付款、退款、工单、对话和观测记录 | 能；恢复成 100 笔样例订单，聊天清空 |
| `customers.sqlite` | 人物画像和每次改动的原话 | 能；恢复成样例画像 |
| `memory.sqlite` | 偏好、短期记忆、变更记录和会话标题 | 能；偏好和记忆清空 |
| `runs.sqlite` | 正在处理的请求的进度 | 能；未完成的请求不能再接着跑 |
| `knowledge.sqlite`、`qdrant/`、`models/` | 资料全文、向量索引、E5 模型 | **不要删**；误删后要重新导入资料 |

## 4 配置

`.env` 至少需要 `DEEPSEEK_API_KEY`。其余配置都有默认值：

| 变量 | 默认值与用途 |
| --- | --- |
| `DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL` | `https://api.deepseek.com`、`deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`；业务、记忆、进度、资料目录与模型缓存 |
| `SUPPORT_AGENT_DB_URL` | 空；非空时只替换业务库 |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_HISTORY_TOKENS` | `2500`；带给模型的对话原文上限 |
| `SUPPORT_HABIT_DAYS` | `60`；习惯在多少天内累计才算数 |
| `SUPPORT_DISABLE` | 空；可填 `experts`、`memory`、`web`、`profile`，用逗号分隔，用于对比或应急关闭 |

**`SUPPORT_DATA_DIR`、`SUPPORT_AGENT_DB_URL` 和 `SUPPORT_QDRANT_URL` 要在启动 Python 前导出为环境变量**，只改 `.env` 不能可靠地移动全部数据；导入和应用必须使用相同设置。Compose 的 `./data/qdrant` 卷需单独调整。

联网搜索复用同一密钥，调用 `/v1/tools/search`，单独计费；兼容 Chat Completions 的替代服务不一定支持。搜索词含有姓名、订单号、邮箱或电话时不发送。

## 5 Agent 怎样协作

```mermaid
flowchart TD
    U[客户消息] --> G[备好事实：全部订单、等按钮的单子、画像与购物习惯、全部规则、用原话查到的商品]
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

- **先备事实，多数一次答完。** 主控开口前就拿到订单现状、全部规则和相关商品，多数问题只调用一次模型。
- **看到结果可以改主意。** 主控最多思考 4 次，每次可以同时用几件工具或请几位专家，最后一次必须作答。
- **单子是唯一的办理入口。** 模型只能出单子，而且要摘出客户决定要办的原话，程序核对过才出。点按钮时，程序在同一事务里重新核对归属、金额和资格再执行；重复点击只返回已有结果。退款要求本人订单、已付款、有余额、没有已有退款，且状态为已下单或已签收。
- **部分失败。** 资料库或联网断开时，用其余事实作答并说明缺了什么。模型不可用时仍给出订单现状，可以重试（从断点继续）、放弃，或直接发新消息。
- **上限与并发。** 每轮最多 16 次模型调用，超过 90 秒不再发起新的调用。同一客户的请求依次处理，不同客户互不等待。

## 6 资料库

### 6.1 怎样找到答案

随项目提供 200 条虚构政策和 200 件商品。E5 Small 在本机生成向量，Qdrant 检索片段，SQLite 保存全文、目录和别名。

- **规则整本带着。** 200 条政策里大部分是重复的套话，程序按重复情况自动去掉后只剩约 3100 token，直接放在提示词最前面，由模型服务缓存。一件事常牵涉好几条规则，这样不会漏，也不用反复查。规则多到超过 6000 token 时，自动改为检索。
- **商品按意思检索。** 每轮用客户原话查一遍，命中后给出整个品类的规格，所以客户不用说型号。主控觉得不够时再看别的品类。
- **引用：** 模型在句子后标资料编号，程序核对编号真实存在，再归成 ① ②。同一句话的几份资料算一个编号。
- **资料没有的：** 照实说没有写；一般常识能帮上忙时联网查，并讲清不是平台的说法。价格、库存、物流位置和预计送达时间系统里没有，不猜。

### 6.2 导入自己的资料

支持 UTF-8 TXT、Markdown、文字型 PDF 和 DOCX。把文件放进一个目录，并编写 `manifest.json`，路径相对该目录：

```json
{
  "products": [
    {"id": "MY-001", "name": "我的无线耳机", "model": "MY-H01", "aliases": ["Wireless Headphones"]}
  ],
  "documents": [
    {"id": "MY-DOC-001", "file": "products/headphones.md", "title": "我的无线耳机说明", "kind": "product", "category": "耳机", "version": "1", "product_id": "MY-001"}
  ]
}
```

要与订单关联，把订单中的商品名登记为别名。停止页面和 API、保持 Qdrant 运行，然后导入并重启：

```bash
python -m scripts.ingest_knowledge --root ./my_knowledge
```

**清单表示整套知识库，不是追加列表：** 没有登记的旧文档会从索引中移除。规则的 `kind` 写 `policy`。

## 7 记忆与画像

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
- **推荐时怎么用：** 程序从订单算出近来常买的品类、复购、退过的和一般花多少，越近的越算数，连同画像交给主控和选购顾问；姓名不发给模型。

**用哪种语言回答：** 默认跟界面一致，中文界面里说“Hey”也用中文答。在偏好页选了语言，或在对话里说“用英文回答”，之后就一直用那种语言，偏好页的开关会跟着变；说明“只这一次”的只管本次会话。

- **怎样变成长期：** 明说“记住”“以后都这样”立即生效；只是提到平时的喜好，三次不同的消息说到同一个意思才转正。也可以在页面上点“现在就记住”。
- **冲突：** 这次说的优先于长期的。客户亲口定下的设置不会被习惯悄悄改掉，只提示他自己决定。
- **失败不影响回复。** 没学成的消息由后台补学，同一条只计一次。

对话历史带最近 10 轮原文，超出 `SUPPORT_HISTORY_TOKENS` 时从最早的开始省略；更早的只留客户说过的话的开头。

## 8 API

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

## 9 测试与评估

```bash
python -m pytest -q                    # 离线回归，不需要密钥
python -m scripts.check_ui             # 离线走查四个页面与付款、退款
# 模拟客户：由模型扮演不同的人自由对话，再由更强的模型评审
python eval/simulate.py people --count 32 --seed 7 --out /tmp/people.json
python eval/simulate.py run --people /tmp/people.json --report /tmp/result.json --jobs 6
# 固定题集：用 --scenarios 换题库，--memory 只测记忆标注
python eval/run_quality.py --jobs 4 --scenarios eval/flow_scenarios.json --report /tmp/flow.json
# 推荐是否贴合客户：有画像和没画像各答一遍，盲评
python eval/advice.py --out /tmp/advice.json
```

`eval/` 下的命令调用真实模型并产生费用，需要先启动 Qdrant 并导入资料。每位客户、每个场景都用独立的临时业务库，不改动 `data/`。

| 评估 | 看什么 |
| --- | --- |
| `simulate.py` | 主要依据，没有标准答案；`--code-root` 可以比较两份代码 |
| `flow_scenarios.json` | 60 组办理流程：只问不办、超期、已取消、同款两次、反悔、越权，用全部 100 笔订单 |
| `advice.py` | 10 个选购问题，比较有没有画像 |
| `quality_scenarios.json` | 79 组：指代、否定、多意图、权限、资金、记忆、资料问答、故障、长对话 |
| `broad_scenarios.json`、`unseen_scenarios.json` | 50 组笼统说法与资料外问题；24 组换了说法的场景 |
| `memory_cases.json` | 64 条偏好标注 |

流程从严：单子、数据库和记忆由程序判定。开放问题从宽：用词对不上时由评审模型看意思。评估成绩和已知问题见[验证记录](eval/results/README.md)。

## 10 部署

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

客户锁只在一个进程内有效，多实例要先改用共享数据库和并发控制；PostgreSQL 尚未适配。

## 11 已知不足与下一步

- **身份与资金：** 接入登录认证；真实支付需要供应商幂等键、回调验签和对账。
- **检索质量：** 政策正文重复多、向量相似，可以先试只编码标题和规定。
- **评估：** 客户和评审都是模型，不代表真实流量，仍需人工抽查。
- **尚未验证：** 联网只看搜索摘要；容器流程、原生 Windows 和多实例没有实测。
