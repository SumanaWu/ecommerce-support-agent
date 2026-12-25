# 电商订单与售后助手

[English](README.en.md) · 中文

一个可以在本地运行的多 Agent 业务应用。规划 Agent 把一句话拆成任务，调度器并行查询、串行准备办理；开放式的售后与选购问题交给顾问 Agent 边查边答；长期偏好由记忆 Agent 单独提取。付款和退款必须逐项点按钮确认，之后才修改数据。

模型使用 DeepSeek，默认 `deepseek-flash`。金额、资格和订单归属由程序和数据库决定，模型只负责理解请求和组织说明。

**所有订单、客户、支付和退款均为本地样例，不会产生真实扣款、退款或通知。**

## 1 目录与扩展

```text
app.py / api.py         Streamlit 与 FastAPI 入口，都调用 SupportService
ui/                     四个页面、运单与小票、插图、资料库组件、中英文界面
src/
  service.py            请求去重、按客户加锁、保存与恢复
  capabilities.py       能力唯一登记处
  planning.py           规划提示、计划校验与授权核对
  orchestrator.py       调度主图：并行查询、串行办理、中断恢复
  experts.py            各项能力的执行函数
  agents/               顾问 Agent、记忆 Agent
  dialogue.py           回答 Agent、引用还原、联网与常识补充
  verify.py             事实核对
  receipts.py           汇总事实并生成回执
  tools.py actions.py   业务工具；待确认动作与事务执行
  preferences.py memory.py storage.py    偏好归一、候选校验与存储
  knowledge.py          资料导入与检索
  context.py telemetry.py llm.py errors.py    输入预算、观测、模型调用与故障分类
  backend/              数据表与样例订单
tests/ eval/ scripts/   离线测试、评估、资料导入与页面走查
knowledge/              清单、200 条政策与 200 件商品
```

建议按表中顺序阅读。**新增一项能力：** 在 `src/capabilities.py` 登记名称、标签、说明和执行函数，并在 `src/experts.py` 实现；规划提示、校验、调度和界面标签会自动生成。办理类能力还要在 `orchestrator.prepare()` 中实现准备逻辑。

更多实现细节见[项目深挖文档](docs/Ecommerce_Agent_Deep_Dive.docx)，历次改动见[优化成果](IMPROVE.md)，许可见 `LICENSE` 与 `NOTICE.md`。

## 2 能做什么

<table>
<thead>
<tr><th nowrap>能力</th><th>当前实现</th><th>边界</th></tr>
</thead>
<tbody>
<tr>
<td nowrap>查询与办理</td>
<td>一句话可以包含多件事：独立查询并行，有依赖和条件的按顺序；付款、退款先出单子，确认后执行，重启后可接着办</td>
<td>聊天里说“确认”不执行资金操作</td>
</tr>
<tr>
<td nowrap>笼统的问题</td>
<td>“桌子能承多重”“我的快递到哪了”直接查资料或本人订单作答，不要求提供型号和订单号。品类清单每轮从资料库读取，换资料不用改代码</td>
<td>由模型理解客户的说法，偶尔会对应错；查什么都无从判断时才反问，并给出选项</td>
</tr>
<tr>
<td nowrap>售后与选购顾问</td>
<td>“有杂音怎么办”“帮我对比几款键盘”，自行查订单、规则和商品目录</td>
<td>只有只读工具，最多 4 步；资料没有品牌和价格，不能按预算筛选</td>
</tr>
<tr>
<td nowrap>资料库问答</td>
<td>本地 E5 编码、Qdrant 检索，回答附原文出处</td>
<td>离线更新；没有 OCR、混合检索或重排序</td>
</tr>
<tr>
<td nowrap>资料以外的内容</td>
<td>先联网搜索，搜不到再用模型常识；由程序注明来源</td>
<td>价格、库存、订单和平台规则不这样补充；内容不代表平台承诺</td>
</tr>
<tr>
<td nowrap>长期偏好</td>
<td>四类回复习惯和三类购物偏好；同义说法归一，可修改、确认、撤销</td>
<td>只影响回答方式和选购建议，不能触发办理</td>
</tr>
<tr>
<td nowrap>事实核对</td>
<td>程序核对金额、期限、日期、“已办理”类说法和回答语言，不合格时改写一次</td>
<td>不能证明每句话都忠实</td>
</tr>
<tr>
<td nowrap>人工工单</td>
<td>明确要求人工或正式投诉时登记本地工单</td>
<td>没有外部通知</td>
</tr>
<tr>
<td nowrap>观测</td>
<td>每个 Agent、模型调用、工具和重试的耗时、token 与结果</td>
<td>不保存对话内容；没有外部监控</td>
</tr>
</tbody>
</table>

客户之间的订单、会话和偏好相互隔离，但客户编号可以随意切换，**没有登录认证**。本项目不能直接处理真实客户的订单。

## 3 快速开始

需要 Python 3.11、Docker 和 DeepSeek API Key，支持 macOS 与 Linux。Windows 请在 WSL2 中运行（未完整实测）。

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

以后启动只需要 `docker compose up -d qdrant` 和最后一条命令。修改源码后需要重启页面。使用 uv 时，用 `uv venv --python 3.11` 和 `uv pip install --python .venv/bin/python -r requirements.txt` 代替创建环境与安装依赖两步。

### 3.1 样例订单

| 客户 | 订单 | 初始可办理 |
| --- | --- | --- |
| `customer_a` | 1001～1007 | 可退 1001、1006；可付 1003；1004 已申请退款，1005 已退款 |
| `customer_b` | 1008～1010 | 可退 1009；可付 1008 |

### 3.2 重置数据

重启和新建会话都不会重置订单。需要重置时，先停止页面和 API，再删除 `data/` 中对应的内容：

| 删除 | 效果 | 恢复方式 |
| --- | --- | --- |
| `business.sqlite` | 清空办理结果和聊天 | 启动时自动建库并填入十笔订单 |
| `memory.sqlite` | 清空偏好和会话状态 | 启动时自动新建 |
| `checkpoints.sqlite` | 清空未完成任务的进度 | 启动时自动新建 |
| `knowledge.sqlite`、`qdrant/`、`models/` | 清空资料索引和 E5 模型 | 先停止 Qdrant 再删；之后启动 Qdrant 并重新导入 |

日常重置只删前三个，连同各自的 `-wal`、`-shm`、`-journal` 文件；保留其余内容就不用重新导入。`knowledge/` 中的原始资料不受影响。

## 4 试一试

空会话页有十二句可以直接点的示例，按能力分组。想按顺序体验，可以在全新数据上用 `customer_a` 依次输入：

| 输入 | 看什么 |
| --- | --- |
| 桌子能承多重？ | 不反问型号，按整个品类作答并附出处 |
| 我的快递到哪了？ | 不用写订单号，先说结论再列订单 |
| 无线耳机一般能用几年？ | 资料里没有的部分单独成段，注明是联网所得 |
| 1001 的耳机有杂音，怎么办？ | 顾问查订单、规则和说明书，给出步骤和后续建议 |
| 同时查 1002 物流和 1003 支付状态，只查询 | 两项并行查询，没有资金动作 |
| 我要申请退款 | 列出可退订单供勾选，逐项确认；不能退的写明原因 |
| 1002 已签收才准备退款，否则只查物流 | 条件不满足，办理跳过 |
| 准备支付 1003，成功后检查退款资格 | 选择方式并确认后，后续检查自动继续；确认前刷新或重启也能接着办 |
| 以后回答尽量简短，先说结论 | “我的偏好”中出现两项，可以修改和撤销 |
| 切换到 `customer_b`，问 1001 | 看不到其他客户的订单 |

回复下方的“处理过程”列出每一步。更长的多轮脚本见[使用说明](docs/usage_and_scenarios.md)。

## 5 配置

`.env` 至少需要 `DEEPSEEK_API_KEY`。其余配置都有默认值：

| 变量 | 默认值与用途 |
| --- | --- |
| `DEEPSEEK_BASE_URL`、`DEEPSEEK_MODEL` | `https://api.deepseek.com`、`deepseek-flash` |
| `SUPPORT_DATA_DIR` | `data/`；业务、记忆、检查点、知识目录与模型缓存 |
| `SUPPORT_AGENT_DB_URL` | 空；非空时只替换业务库 |
| `SUPPORT_QDRANT_URL` | `http://127.0.0.1:6333` |
| `SUPPORT_PLANNER_TOKENS`、`SUPPORT_ANSWER_TOKENS` | `8000`、`16000`；规划、回答与顾问的输入预算 |
| `SUPPORT_CANDIDATE_DAYS` | `60`；观察中的偏好只累计这段时间内的说法 |
| `SUPPORT_OBSERVED_DAYS` | `180`；观察得来的偏好超过这段时间未提到就暂停 |
| `SUPPORT_DISABLE` | 空；可填 `advisor`、`memory`、`verify`、`web`，用逗号分隔，用于对比或应急关闭 |

**前三个 `SUPPORT_` 数据配置要在启动 Python 前导出为环境变量**，只改 `.env` 不能可靠地移动全部数据；导入和应用必须使用相同设置。Compose 的 `./data/qdrant` 卷需单独调整。

联网搜索复用同一密钥，调用 `/v1/tools/search`，单独计费；兼容 Chat Completions 的替代服务不一定支持。搜索词含有订单号、邮箱或电话时不发送。

## 6 Agent 怎样协作

| 角色 | 用模型 | 职责 |
| --- | --- | --- |
| 规划 Agent | 是 | 拆分任务、对应在售品类，也可直接回答或澄清 |
| 售后与选购顾问 | 是 | 开放式问题：先查事实，再给结论、依据和步骤 |
| 回答 Agent | 是 | 依据本轮结果说明并标注来源，补充资料以外的内容 |
| 记忆 Agent | 是 | 与规划并行，只提取偏好候选；没有偏好信号就不调用 |
| 执行器与事实核对 | 否 | 查询数据库或资料库、准备办理、核对事实 |

```mermaid
flowchart TD
    U[用户消息] --> P[规划 Agent]
    U -->|有偏好信号| M[记忆 Agent]
    K[(资料库品类)] --> P
    P --> S[调度器]
    M --> S
    S -->|只读任务，并行| E[执行器：订单 支付 退款 资料 联网 帮助]
    S -->|开放式问题| A[售后与选购顾问]
    S -->|综合说明| C[回答 Agent]
    C --> V{程序核对事实}
    A --> V
    V -->|不合格，改一次| C
    E --> S
    V -->|资料没有| W2[联网或常识补充，注明来源]
    V --> S
    W2 --> S
    S -->|付款 退款 工单，串行| W[准备方案]
    W --> S
    S --> R[汇总回执]
    R -->|需要选择或确认| B[等待按钮]
    B --> S
    R --> O[保存回复、偏好与观测记录]
```

- **计划把关。** 能推导的字段由程序补齐。付款或退款的订单号不是来自原话或近期订单、漏掉了提到的订单，或违背“不要”“只查”时，附上原因让模型重写。准备反问时也要先复核一次能不能查到。
- **部分失败。** 某个来源失败时用其余结果作答，并说明缺了什么；全部失败时给出真正原因。规划失败不会锁住会话。
- **业务规则。** 退款要求本人订单、已付款、有余额、没有已有退款，且状态为已下单或已签收；支付只接受待付款。业务变更与动作结果在同一事务内提交，重复确认只回放结果。退款申请已记录不代表到账。
- **上限与并发。** 每轮最多 8 次模型调用，超过 90 秒不再发起新的调用。同一客户的请求依次处理，不同客户互不等待。
- **输入预算。** 模型读取最近 6 轮，以及近期订单、已办事项等结构化数据。超出预算时先删历史中的引用，再截短旧回复；当前问题、规则和本轮事实不裁剪。没有自动摘要。

## 7 资料库

### 7.1 怎样找到答案

随项目提供 200 条虚构政策和 200 件商品。E5 Small 在本机生成向量，Qdrant 检索片段，SQLite 保存全文、目录和别名。

- **商品：** 先按编号、名称、型号或别名精确定位，再看订单里买的是什么，最后按品类查全部款式：各款相同就直接给结论，不同就分别说明。资料里没有的品牌或型号会直接说明，不套用相近商品。
- **引用：** 每次检索最多保留 6 段。模型用 `S1`、`S2` 引用，程序校验后还原；页面显示为 ¹ ²，点开可看原文。
- **语言：** 中英文问题共用同一份中文资料，跨语言检索仍可能漏掉内容。

### 7.2 资料没有的内容

公开知识能帮上忙时（选购常识、原理、法规），先联网搜索，搜不到再用模型常识。补充内容单独成段，标题写明“联网搜索所得”或“AI 的通用常识，未经查证”；标题由程序按实际依据加上，联网内容里的金额、期限和日期必须能在搜索结果中找到。问到平台不卖的商品时，先说明没有，再直接用常识给参考并注明，不联网。价格、库存、某一款商品的参数、订单和平台规则只有平台知道，不这样补充。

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

记忆 Agent 只从原话中提取候选，是否采用由程序决定。支持详略、内容组织、语言、语气，以及品牌、品类、预算。

| 环节 | 规则 |
| --- | --- |
| 同义归一 | “详细点”“讲细一些”“in detail”算同一种说法 |
| 明确或观察 | “请记住”“以后”立即生效；普通说法要在 60 天内由三个不同请求给出；“这一次”和替别人提的要求不记 |
| 冲突 | 明确优先于观察；都明确时以后说的为准；观察互相矛盾则都不采用 |
| 优先顺序 | 本轮要求，其次较新的明确设置，最后是观察所得 |
| 过期 | 观察得来的偏好 180 天未提到就暂停并请用户确认，不删除数据 |

“我的偏好”页显示每条偏好的来源原话，可以修改、确认、忘记和撤销。偏好写入失败不影响业务回复，由后台自动重试。

订单指代只在当前会话内有效，新会话不会沿用旧订单，避免把新任务办到旧订单上。

| 文件 | 内容 |
| --- | --- |
| `business.sqlite` | 订单、支付、退款、工单、请求、待确认动作和观测记录 |
| `memory.sqlite` | 偏好、原话证据、变更记录、补写队列和会话状态 |
| `checkpoints.sqlite` | 任务计划、节点进度和等待位置 |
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
| `POST /requests/{id}/select-orders`、`/select-payment-method` | 提交或取消选单、支付方式 |
| `POST /requests/{id}/resume` | 确认或取消当前资金动作 |
| `GET /users/{user}/sessions` | 最近会话 |
| `GET /users/{user}/memories`，`PUT`、`DELETE /…/{key}` | 读取、设置、忘记偏好 |
| `POST /users/{user}/memories/{key}/confirm`、`/restore` | 确认或撤销偏好 |
| `GET /requests/{id}/metrics`、`GET /metrics/summary` | 单次请求与汇总观测 |
| `GET /knowledge/documents`、`/{document_id}` | 浏览资料与原文 |

- 新消息用新的 `request_id`，重试用原编号；去重范围是客户加请求编号。消息最多 2000 字符。
- 选择时提交 `input_id`，确认时提交 `current_action.action_id`；路径中始终是原聊天编号。选择支付方式不等于付款。
- 处理中返回 202，请求体错误 422，冲突 409，规划失败 503（没有任何业务动作，可直接重试）。业务拒绝仍可能返回 200，应检查任务和动作结果。

## 10 测试与评估

```bash
python -m pytest -q                    # 离线回归，不需要密钥
python -m scripts.check_ui             # 离线走查四个页面与选单、付款、退款
python eval/run_quality.py --jobs 4 --repeats 3 --report /tmp/quality.json
python eval/run_quality.py --jobs 4 --scenarios eval/broad_scenarios.json --report /tmp/broad.json
python eval/run_quality.py --jobs 4 --scenarios eval/unseen_scenarios.json --report /tmp/unseen.json
python eval/run_quality.py --memory --report /tmp/memory.json
```

后四条调用真实模型并产生费用，需要先启动 Qdrant 并导入资料。每个场景使用独立的临时业务库，不改动 `data/`。

| 题集 | 内容 |
| --- | --- |
| `quality_scenarios.json` | 79 组：指代、否定、多意图、权限、资金流程、记忆、资料问答、开放式问题、故障、长对话 |
| `broad_scenarios.json` | 50 组：笼统的说法，以及资料里没有的内容；`x-` 开头的 26 组不参与调试 |
| `unseen_scenarios.json` | 24 组换了说法的场景 |
| `memory_cases.json` | 64 条偏好标注 |

由程序检查操作、订单、动作和数据库状态，包括杀掉进程后恢复、资料库断开和模型故障。`--only` 只跑指定分类，`--code-root` 可用同一套场景比较两份代码。[结果与局限](eval/results/README.md)。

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
- **记忆：** 生僻的同义说法不能合并计数，能否提取到仍取决于模型。数据留存治理、旧数据迁移和历史隔离需另定范围。
- **评估：** 场景由本项目编写，不代表真实客户流量；回答是否得体仍需人工抽查。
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
| 输入框不可用 | 先完成或取消当前的选单、确认 |
| 请求显示还没处理完 | 点“继续处理”，不要另发一遍资金事项 |
| 出现“重试”“放弃” | 还没有任何业务动作，可以重试，也可以直接发新消息 |
| 支付后订单仍为 `placed` | 订单进度与付款状态是两个字段，`placed` 表示尚未发货 |
| 偏好一直在观察 | 点“对，记住”，或在对话里说“请记住……” |
| SQLite locked | 只运行一个实例 |
| Qdrant 版本警告 | 客户端 1.20.0 与服务端 1.16.2 有差距，本地读写正常，尚未对齐 |
