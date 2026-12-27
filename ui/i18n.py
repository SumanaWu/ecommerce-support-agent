"""界面文案的英文翻译。只翻译界面文字，客户原话、业务数据和资料原文保持不变。"""
import csv
from pathlib import Path

import streamlit as st

from src.preferences import CHOICES, amount

EN = dict(line.split('|', 1) for line in '''电商订单与售后助手|Orders & After-sales Assistant
直接问，或者点一句试试。|Just ask, or tap a line to try it.
换一批|Show others
正在看天气和你的订单|Checking the weather and your orders
{0}天气|{0} weather
假期|Holiday
你的订单|Your orders
你提到过|You mentioned
你的习惯|Your habits
介绍一下 {0}|Tell me about the {0}
我买的{0}怎么保养？|How do I look after the {0} I bought?
{0}，{1}|Hi {0}! {1}
夜深了，有什么要帮忙的，直接说就好。|Good evening. Tell me what you need.
早上好，有什么要帮忙的，直接说就好。|Good morning. Tell me what you need.
上午好，有什么要帮忙的，直接说就好。|Good morning. Tell me what you need.
中午好，有什么要帮忙的，直接说就好。|Good afternoon. Tell me what you need.
下午好，有什么要帮忙的，直接说就好。|Good afternoon. Tell me what you need.
晚上好，有什么要帮忙的，直接说就好。|Good evening. Tell me what you need.
对话|Chat
资料库|Library
我的偏好|My preferences
使用指南|Guide
后台管理|Back office
左侧选中的客户是谁、助手正在怎么处理、有哪些限制。|Who the customer on the left is, what the assistant is doing, and the limits it works under.
核对员|Clerk
备好事实|Gather facts
核对数字|Check figures
回复客户|Reply
主管开口前先读好全部订单、等按钮的单子、画像、规则和相关商品|Before the lead speaks: all orders, waiting slips, the profile, the rules and related products
直接面对客户，自己决定查什么、请谁、出不出单子；看到结果还能改主意|Talks to the customer and decides what to look up, whom to ask and whether to prepare a slip; can change course after seeing results
金额、期限和日期在依据里找不到时，让主管改一次|If an amount, period or date is not in the evidence, the lead rewrites once
付款、退款和工单只出单子，客户点了按钮才办|Payments, refunds and tickets are only slips until the customer presses the button
主管要出单子时才到场，只看对话，判断客户是真的要办，还是在打听或说情况；没他点头单子出不来|Comes in only when a slip is being prepared, reads only the chat, and judges whether the customer wants it done or is asking or describing; without a yes there is no slip
留意客户的习惯、对回答的要求和近况，更新记忆和画像|Notices habits, wishes about replies and changes in the customer's life, and updates memory and profile
第 1、2 轮和每第 4 轮在回复之后概括，不占等待时间|Written after the reply on turns 1 and 2 and every 4th one, so nobody waits for it
问题要从好几个角度查证，或平台资料和公开知识要一起看|For questions that need checking from several angles, or both store documents and public knowledge
售后情况牵涉好几笔订单、好几条规则或相互矛盾的说法，要逐项查清才能判断|For after-sales cases with several orders, several rules or conflicting accounts
客户想挑东西、比较几款，或描述了一个用途想知道买什么|For choosing or comparing products, or finding one for a purpose
主管和专家都能按需使用|The lead and the experts can use it when needed
只有主管能用|Only the lead can use it
最多 {0} 步|Up to {0} steps
最近平均 {0}|Recent average {0}
没有完成|Not finished
正在处理，已经 {0}|Working, {0} so far
最近一轮用了 {0}|The latest turn took {0}
最近一轮没有完成|The latest turn did not finish
还没有对话。去对话页说句话，这里会跟着亮起来|No conversation yet. Say something in the chat and this lights up
主管思考|Lead's thinking
每次可以同时用几件工具，最后一次必须作答|Several tools can run each time; the last time must give an answer
{0} / {1} 次|{0} / {1} times
模型调用|Model calls
主管、核对员和专家加在一起，到上限就收尾|Lead, clerk and experts together; the turn wraps up at the limit
处理时间|Time
超过就不再发起新的调用|No new calls start after this
{0} / {1} 秒|{0} / {1} s
对话原文|Conversation kept
带最近 {0} 轮，超出上限从最早的开始省略|The last {0} rounds; past the limit, the oldest go first
习惯转为长期|Habit becomes long-term
{0} 天内说到同一个意思|The same meaning within {0} days
无理由退货期|No-reason return period
没发货的直接取消退款；签收次日算第一天，期内直接退款，过期的先记录、等审核|Unshipped orders are cancelled and refunded at once. Day one is the day after delivery: refunded at once within it, recorded for review after it
确认取消并退款|Cancel and refund
这笔还没发货。确认后订单取消、款直接退回，不用等审核。|Not shipped yet. Confirm and the order is cancelled and refunded at once, with no review.
订单已取消，款已直接退回。只改了本地订单，没有真实转账。|Order cancelled and refunded at once. Only the local order changed; no real money moved.
取消并退款|cancel and refund
可选环节|Optional parts
在 .env 的 SUPPORT_DISABLE 里关闭，重启后生效|Turn off with SUPPORT_DISABLE in .env, then restart
请专家|Experts
联网|Web
画像|Profile
处理了几轮|Turns handled
一半的回复快于|Half of replies under
九成的回复快于|90% of replies under
每轮输入 token|Input tokens per turn
其中来自缓存|From cache
出错次数|Errors
主线|Main line
同时进行|At the same time
出单子时|When preparing a slip
按需请专家|Experts, if needed
按需用工具|Tools, if needed
回复之后|After the reply
实时流程|Live flow
跟着这位客户最近的一轮走，每秒更新。点一个环节看它做什么。|Follows this customer's latest turn, updated every second. Click a step to see what it does.
运行限制|Limits
由程序执行，模型改不了。进度条是最近一轮用了多少。|Enforced by code; the model cannot change them. Bars show how much the latest turn used.
最近用量|Recent usage
还没有记录。|Nothing recorded yet.
这位客户最近 {0} 轮，只记耗时和用量，不记对话内容。|This customer's last {0} turns. Only time and usage are recorded, never the conversation.
谁|Who
调用次数|Calls
平均耗时|Average time
每次输入 token|Input tokens per call
每次输出 token|Output tokens per call
出错|Errors
开|on
关|off
{0} 秒|{0} s
{0} 次|{0} times
{0} 天|{0} days
完成|Done
客户编号|Customer ID
选一位演示客户，也可以输入新的编号，不是登录。每位客户只能看到自己的订单。这里是本地模拟，不会真的扣款或退款。|Pick a demo customer or type a new ID; it is not a login. Each customer only sees their own orders. This is a local simulation; no real money moves.
{0} 岁|age {0}
上班族|Office worker
大学生|College student
宝妈|Mother of young kids
装修工人|Renovation worker
退休教师|Retired teacher
杭州|Hangzhou
武汉|Wuhan
成都|Chengdu
沈阳|Shenyang
苏州|Suzhou
会话标题|Chat title
新建会话|New conversation
最近的会话|Recent conversations
{0} 轮对话 · {1}|{0} turns · {1}
今天想处理哪件事？|What do you need sorted today?
订单与物流|Orders and delivery
我的快递到哪了？|Where are my parcels?
哪些订单还没付款？|Which orders are still unpaid?
商品与规则|Products and rules
{0}有哪些使用限制？|What are the limits of the {0}?
有哪些商品可以看？|What products do you have?
几天内能退货？运费谁出？|What is the return window?
售后与选购|Help and shopping
周末去露营，有什么能带的？|What should I take camping?
付款与退款|Payments and refunds
帮我付 {0} 这笔订单|Please pay for order {0}
我的订单都付清了吗？|Are all my orders paid?
能退的订单都帮我申请退款|Refund all eligible orders
资料里没有的|Beyond the library
无线耳机一般能用几年？|How long do headphones last?
冰箱一般选多大的？|What size of fridge is typical?
习惯和多件事|Habits and combos
以后回答尽量简短，先说结论|Always keep answers short
{0} 到哪了？{1} 能退吗？|Track {0}, check {1} refund
列出我的订单，再说说怎么退货|List my orders, then explain how returns work
{0} 有问题，怎么处理？|{0} is faulty. What can I do?
商品有问题该怎么处理？|What should I do if a product is faulty?
{0} 的物流到哪了|Where is order {0}?
填入|Use
把这句填进输入框：{0}|Put this in the message box: {0}
显示更早的 {0} 轮|Show {0} earlier turns
重试|Try again
放弃|Dismiss
已放弃。|Dismissed.
订单|Order
商品|Item
状态|Status
金额|Amount
说明|Note
付款|Payment
可退金额|Refundable
退款进度|Refund
付款方式|Payment method
{0} 下单|Ordered {0}
{0} 签收|Delivered {0}
显示其余 {0} 笔|Show {0} more
显示其余 {0} 笔（已勾 {1} 笔）|Show {0} more ({1} ticked)
收起来|Show less
展开全部|Show all
收起更早的对话|Hide earlier turns
会话名称|Chat name
清空就恢复自动标题|Leave empty for the automatic title
订单 {0}：{1}，{2} 下单|Order {0}: {1}, placed {2}
{0}现在{1} {2}℃，今天 {3}～{4}℃|{0} now: {1}, {2}℃; today {3}–{4}℃
晴|clear
多云|partly cloudy
阴|overcast
有雾|foggy
毛毛雨|drizzle
冻雨|freezing rain
小雨|light rain
中雨|rain
大雨|heavy rain
小雪|light snow
中雪|snow
大雪|heavy snow
阵雨|showers
强阵雨|heavy showers
阵雪|snow showers
强阵雪|heavy snow showers
雷阵雨|thunderstorm
雷阵雨夹冰雹|thunderstorm with hail
改名|Rename
全选|Select all
全不选|Clear all
只选能直接退的|Only instant refunds
未付款|Not paid
已下单|Placed
运输中|In transit
已签收|Delivered
订单已取消，不能付款|This order is cancelled and cannot be paid
付款状态已变化，请重新查看|The payment status has changed; please check again
样例数据的格式更新了。请停止应用，删除数据目录里的 business.sqlite，再重新启动。|The sample data format has changed. Stop the app, delete business.sqlite in the data folder and start again.
订单已取消|This order was cancelled
付款单|Payment slip
退款单|Refund slip
应付金额|Amount due
退款金额|Refund amount
已付款|Paid
已登记|Recorded
已取消|Cancelled
未办理|Not done
确认付款|Confirm payment
确认退款|Confirm refund
提交申请|Submit request
先选择付款方式|Choose a payment method first
付款已记录在本地订单。|The payment is recorded on the local order.
已直接退款，不用等审核。只改了本地订单，没有真实转账。|Refunded at once, no review needed. Only the local order changed; no real money moved.
已帮你记录，等待审核回复。现在还没有退款。|Your request is recorded and waiting for a review reply. Nothing has been refunded yet.
参考资料|References
回答时查过|Looked up
网页|Web
处理过程|How this was handled
模型 · 输入 {0}，输出 {1}|Model · {0} in, {1} out
 · 重试 {0} 次| · {0} retries
总耗时|total time
次模型调用|model calls
token|tokens
输入 {0} token（其中 {1} 来自缓存），输出 {2} token。|{0} input tokens ({1} from cache), {2} output tokens.
传送带上的包裹|Parcels on a conveyor belt
开发者视图|Developer view
这一轮没有调用工具：订单和相关资料在回答前已经读好，主管直接作答，所以 steps 是空的。|No tools were called this time: the orders and related material were read beforehand and the lead answered directly, so steps is empty.
条形的左端是开始的时刻，重叠的部分在同时进行；会话标题在回复之后才做，不算在总耗时里。|Each bar starts when that step began; overlapping bars ran at the same time. The chat title is written after the reply and is not part of the total.
资料库还是空的|The library is empty
先停止应用，再运行下面的命令导入资料，完成后重新启动。|Stop the app, run the command below to import documents, then start it again.
搜索规定、商品、型号或编号|Search rules, products, models or numbers
清空搜索|Clear search
分类|Categories
平台政策|Policies
商品资料|Products
{0} 条|{0} entries
同类都有|All of these
编号|Number
以下几条对全部 {0} 份资料都适用，只在这里写一次|These notes apply to all {0} documents, so they are written once here
找到 {0} 条|{0} found
没有完全匹配的内容，下面 {0} 条最接近|No exact match. These {0} are the closest
没有找到相关资料|Nothing found
换一个更短的词试试，或者直接去对话里提问。|Try a shorter word, or ask in the chat.
最近变更|Recent changes
人物画像|About you
首页问候|Home greeting
推荐商品时参考。客户在对话里说到自己的情况变了，会跟着更新；点一下也能改。|Used when recommending products. It updates when the customer mentions a change in the chat; click one to edit it.
还不知道|Not known yet
性别|Gender
年龄|Age
地区|Region
身份|Occupation
家庭|Household
居住|Home
兴趣|Interests
日常场景|Daily life
消费水平|Spending
看重|Looks for
决策习惯|How you decide
女|Female
男|Male
画像里没有这一项|The profile has no such field
年龄需要是 1 到 120 的整数|Age must be a whole number from 1 to 120
你在这里设置的|You set this here
不对|Not right
修改|Change
忘记|Forget
撤销|Undo
保存|Save
已忘记：{0}|Forgotten: {0}
已更新你的画像：{0}，{1}|Profile updated: {0}, {1}
例如：品牌A|For example: Brand A
记住了|remembered
改成了|changed to
例如：优先站内文字联系|For example: in-app messages first
目录|Contents
账户与身份|Account & identity
下单与库存|Ordering & stock
价格与促销|Pricing & promotions
优惠券|Coupons
支付与安全|Payment & security
配送范围|Delivery area
发货与时效|Dispatch & timing
地址与改派|Address changes
签收与验货|Receipt & inspection
取消订单|Cancellations
无理由退货|No-reason returns
质量售后|Quality issues
退货物流|Return shipping
换货与维修|Exchange & repair
发票与凭证|Invoices & proof
隐私与资料|Privacy & data
商品描述与兼容|Descriptions & compatibility
评价与内容|Reviews & content
客服与争议|Support & disputes
这条还没处理完。|This has not finished yet.
你的订单目前是这样，重试后会接着处理：|Here is where your orders stand. Retrying picks up where it stopped:
看你的订单|Reading your orders
判断怎么做|Deciding what to do
根据结果再想想|Thinking over the results
思考过程|How it was worked out
基本情况|Basics
生活|Lifestyle
Switch to English|切换到中文
购物|Shopping
这一步没有成功|This step did not succeed
客服主管|Lead agent
记忆|Memory
人工工单|Support ticket
登记工单|Record the ticket
不办了|Never mind
还没有付款，请核对后确认。|Not paid yet. Check the details, then confirm.
符合七日无理由退货，确认后直接退款，不用等审核。|Within the seven-day no-reason return. Confirm and it is refunded at once, with no review.
这笔要先审核。确认后帮你记录申请，再等回复。|This one needs a review. Confirm to record the request, then wait for a reply.
点一下才会登记。只记录在本地，没有真人实时接单。|Nothing is recorded until you click. It stays local; no one is on call.
已登记在本地，没有真人实时接单。|Recorded locally; no one is on call.
没有办理。|This was not processed.
已换成后面的新单子|Replaced by a newer slip below
按你的意思撤掉了|Withdrawn as you asked
订单金额已变化，请重新发起|The order amount changed. Please start again
退款方式已变化，请重新发起|How this refund is handled has changed. Please start again
要退哪几笔？|Which orders do you want refunded?
申请退款|Request refund
先不退了|Not now
没有选择要退的订单。|No orders were chosen for a refund.
已选 {0} 笔，合计 {1}。点按钮后才会办理。|{0} selected, {1} in total. Nothing happens until you click.
直接退款|refunded at once
要审核|needs review
选好后再提交，不选就什么都不会发生。|Pick the orders first. Nothing happens until you submit.
已记住：{0}，{1}|Remembered: {0}, {1}
你说过 {2} 次，已转为长期记忆：{0}，{1}|Mentioned {2} times, now a long-term memory: {0}, {1}
只在这次会话里：{0}，{1}|For this conversation only: {0}, {1}
先记在短期记忆：{0}，{1}（{2}/{3}）|Noted in short-term memory: {0}, {1} ({2}/{3})
回答详略|Level of detail
回复语言|Reply language
表情符号|Emoji
内容组织|Structure
语气|Tone
关注品类|Categories of interest
常选品牌|Preferred brands
购物预算|Budget
联系方式|Contact
自定义风格|Custom style
自定义|Add your own
写一个品类|Name a category
简洁|Brief
详细|Detailed
可用|On
不可用|Off
友好|Friendly
正式|Formal
自然|Casual
先说结论|Conclusion first
分步骤|Step by step
列要点|Bullet points
用表格|Tables
最多 {0}|Up to {0}
至少 {0}|At least {0}
订单不存在或无权访问|Order not found or not accessible
已付款，无需再次支付|Already paid, no further payment needed
已退款，不能再次支付|Already refunded, cannot be paid again
已完成退款，无需重复申请|Already refunded, no new request needed
已有退款申请，正在处理中|A refund request is already in progress
订单尚未付款|The order has not been paid
没有可退余额|No refundable balance
仅已付款的已下单或已签收订单可申请退款|Only paid orders that are placed or delivered can be refunded
未找到支付记录|No payment record found
这张单子不存在|This slip no longer exists
请至少选择一笔列表里的订单|Choose at least one order from the list
请选择列表中的付款方式|Choose a payment method from the list
请求编号已用于其他内容|This request number was already used
这条请求不能放弃|This request cannot be dismissed
没有这个选项|No such option
这条记忆已经不在了|This memory is no longer there
预算的最高金额不能低于最低金额|The maximum cannot be lower than the minimum
已下单，尚未发货|Placed, not shipped yet
已发货，运输中|Shipped, in transit
待付款|Awaiting payment
已退款|Refunded
已记录，等审核回复|Recorded, awaiting review
已批准|Approved
已完成|Completed
银行卡 / Card|Card
Visa卡|Visa
支付宝|Alipay
微信支付|WeChat Pay
编号只允许1至64位字母、数字、下划线、短横线|IDs may only use 1 to 64 letters, digits, underscores and hyphens
模型服务拒绝了当前密钥，请检查 .env 中的 DEEPSEEK_API_KEY。|The model service rejected the API key. Check DEEPSEEK_API_KEY in .env.
模型服务账户余额不足，请充值后重试。|The model service account is out of credit. Top it up and try again.
模型服务繁忙，请稍后重试。|The model service is busy. Please try again shortly.
模型服务不接受本次请求，请换个说法重试。|The model service refused this request. Try wording it differently.
服务响应超时，请稍后重试。|The service took too long to respond. Please try again.
本次处理暂未完成，请稍后重试。|This could not be completed. Please try again shortly.
{0} 已办理|{0}: done
{0} 已取消|{0}: cancelled
{0} 没有办成|{0}: not completed
{0} 等你确认|{0}: waiting for you
上下文记忆|Conversation memory
不再记着“{0}”|no longer remembering “{0}”
不对，删掉|Not right, delete
不限|No limit
习惯转为长期：“{0}”|habit became long-term: “{0}”
从你的习惯里学到的|Learned from your habits
以后都这样|Always do this
你亲口说的|You said so
例如：先给结论，别说客套话；涉及金额时把算式写出来。|For example: lead with the answer, skip the pleasantries, show the sums.
例如：品牌A、品牌B|For example: Brand A, Brand B
再出现 {0} 次就转为长期，第一次记录还有 {1} 天过期|{0} more to become long-term; the first note expires in {1} days
助手和你说话的口吻|How the assistant should sound
助手记得什么|What the assistant remembers
只保存在本地，不会真的发通知|Stored locally; nothing is ever sent
只在这次会话里有效|Only for this conversation
可以同时选几种|Pick as many as you like
和你定下的“{0}”不一样，要不要换由你决定|Differs from “{0}”, which you set. Your call
回答里要不要出现表情|Whether replies may use emoji
多个品牌用顿号隔开|Separate brands with commas
恢复默认|Reset
拖动滑块，或者直接输入金额|Drag the slider or type the amounts
换成这个|Switch to this
推荐时会优先想到这些|Considered first when recommending
撤销，恢复为“{0}”|undone, back to “{0}”
撤销，恢复为没有设置|undone, back to not set
收起|Close
选择|Choose
改完立即生效，只影响回答方式和选购建议，不会触发付款或退款。|Changes apply at once. They only affect how you are answered and advised, never payments or refunds.
改成了“{0}”|changed to “{0}”
最低金额|Minimum
最高金额|Maximum
每次回答都会用到|Used in every reply
没有设置时，跟界面语言一致|Follows the interface language unless set
清空上下文|Clear
发到对话里|Send to chat
再看一遍|Play again
打开这一页|Open this page
搜索问题，例如：退款|Search, for example: refund
没有找到。换个词试试，或者直接去对话里问。|Nothing found. Try another word, or just ask in the chat.
第 {0} 步做完了|Step {0} done
这个脚本全部走完了。|You have finished this script.
现在就记住|Remember now
现在没有。试着在对话里说“这次讲详细一点”。|Nothing yet. Try saying “more detail this time” in the chat.
用你自己的话告诉助手怎么回答|Tell the assistant in your own words
短一点，还是讲清来龙去脉|Short, or with the full story
短期记忆|Short-term memory
长期记忆|Long-term memory
英语|English
订单 {0}|Order {0}
记住了“{0}”|remembered “{0}”
记得最近 {0} 轮原话，最多 {1} 轮|Remembers the last {0} turns word for word, up to {1}
还没有。在上面设置，或者在对话里说“以后都先说结论”。|Nothing yet. Set something above, or say “always lead with the answer” in the chat.
这次会话里聊过的订单和办过的事，新建会话后重新开始|Orders discussed and things done in this conversation; a new conversation starts fresh
这次的要求，和还没满三次的习惯|Requests for this time, and habits seen fewer than three times
针对什么商品，可不填|For which products (optional)
无效决定|Invalid decision
无申请|None
没有可以撤销的变更|There is no change to undo
没有这一项偏好|No such preference
没有这种单子|No such slip type
消息需为1至2000个字符|Messages need 1 to 2000 characters
目前没有可以申请退款的订单|No orders can be refunded right now
请求不存在|Request not found
退款选单|Refund picker
预算需要写成最低和最高|A budget needs a minimum and a maximum'''.splitlines())
# 商品大类和品类的英文名跟着商品表走，加品类时不用再来这里登记。
with (Path(__file__).resolve().parents[1] / 'knowledge/catalog/categories.csv').open(encoding='utf-8', newline='') as file:
    for row in csv.DictReader(file):
        EN |= {row['大类']: row['大类英文'], row['品类']: row['品类英文']}


def english():
    return st.session_state.get('language') == 'English'


def speaking():
    """客户没有指定回复语言时，用界面的语言。"""
    return '英语' if english() else '中文'


def tr(text, *values):
    """按当前语言返回文案；{0}、{1} 由 values 填入。未收录的内容原样返回。"""
    template = EN.get(text, text) if english() else text
    return template.format(*values) if values else template


def phrase(key, value):
    """偏好的值写成当前界面语言的短语。"""
    if key == 'shopping_budget':
        low, high, unit = value.get('min'), value.get('max'), value.get('currency', '')
        text = f'{amount(low)}–{amount(high)}{unit}' if low and high else tr('最多 {0}', amount(high) + unit) if high is not None else tr('至少 {0}', amount(low) + unit)
        return ' '.join(p for p in (tr(value.get('for', '')), text) if p)
    names = CHOICES.get(key, {})
    return '、'.join(tr(names.get(v, v)) for v in value) if isinstance(value, list) else tr(names.get(value, value))
