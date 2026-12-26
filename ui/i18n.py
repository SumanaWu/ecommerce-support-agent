"""界面文案的英文翻译。只翻译界面文字，客户原话、业务数据和资料原文保持不变。"""
import streamlit as st

from src.preferences import ENGLISH
from src.receipts import EN as RECEIPT_EN

EN = RECEIPT_EN | ENGLISH | dict(line.split('|', 1) for line in '''电商订单与售后助手|Orders & After-sales Assistant
本地模拟，不会真的扣款或退款|Local simulation. No real money moves.
对话|Chat
资料库|Library
我的偏好|My preferences
使用指南|Guide
客户编号|Customer ID
用来切换演示客户，不是登录。每位客户只能看到自己的订单。|Switches between demo customers; it is not a login. Each customer only sees their own orders.
新建会话|New conversation
最近的会话|Recent conversations
{0} 轮对话 · {1}|{0} turns · {1}
今天想处理哪件事？|What do you need sorted today?
用平常说话的方式问就行，说得笼统也没关系。下面每句都可以直接点。|Ask in plain words; vague is fine. Every line below can be sent as is.
订单与物流|Orders and delivery
不写订单号也能查|No order number needed
我的快递到哪了？|Where are my parcels?
哪些订单还没付款？|Which orders are still unpaid?
商品与规则|Products and rules
查资料库，附上原文出处|Answers cite the documents
桌子能承多重？|How much can the desk hold?
猫碗能放洗碗机吗？|Is the cat bowl dishwasher safe?
煮饭的锅能干烧吗？|Can the rice cooker be heated empty?
{0}有哪些使用限制？|What are the limits of the {0}?
有哪些商品可以看？|What products do you have?
几天内能退货？运费谁出？|What is the return window?
售后与选购|Help and shopping
顾问边查边给建议|Advice backed by lookups
周末去露营，有什么能带的？|What should I take camping?
付款与退款|Payments and refunds
先出单子，你确认了才办|You confirm every slip
帮我付 {0} 这笔订单|Please pay for order {0}
我的订单都付清了吗？|Are all my orders paid?
能退的订单都帮我申请退款|Refund all eligible orders
资料里没有的|Beyond the library
联网补充，并注明来源|Web lookups, clearly noted
无线耳机一般能用几年？|How long do headphones last?
冰箱一般选多大的？|What size of fridge is typical?
习惯和多件事|Habits and combos
记住偏好，一句话办几件|Remembers what you prefer
以后回答尽量简短，先说结论|Always keep answers short
查 {0} 物流，看 {1} 能退吗|Track {0}, check {1} refund
列出我的订单，再说说怎么退货|List my orders, then explain how returns work
{0} 有问题，怎么处理？|{0} is faulty. What can I do?
商品有问题该怎么处理？|What should I do if a product is faulty?
输入问题，例如：1002 的物流到哪了|Ask a question, for example: where is order 1002?
先完成上面这一步，再继续提问|Finish the step above before asking something else
显示更早的 {0} 轮|Show {0} earlier turns
这条请求还没处理完。|This request has not finished yet.
继续处理|Continue
重试|Try again
放弃|Dismiss
已放弃。|Dismissed.
正在理解你的问题|Reading your question
正在处理：{0}|Working on: {0}
正在整理结果|Putting the answer together
理解需求|Understand
整理回复|Write reply
另外 {0} 项|{0} more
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
已下单|Placed
运输中|In transit
已签收|Delivered
订单已取消|This order was cancelled
付款单|Payment slip
退款申请单|Refund request
应付金额|Amount due
退款金额|Refund amount
已付款|Paid
已登记|Recorded
已取消|Cancelled
未办理|Not done
确认付款|Confirm payment
确认退款|Confirm refund
取消支付|Cancel payment
取消本项|Cancel this one
请选择付款方式|Choose a payment method
先选择付款方式|Choose a payment method first
还没有执行，请核对后确认。|Nothing has happened yet. Check the details, then confirm.
等前面的操作完成后再确认。|You can confirm this once the earlier step is done.
等前面的操作完成后再核对。|This will be checked once the earlier step is done.
等前面的步骤确定订单。|Waiting for an earlier step to find the order.
付款已记录在本地订单。|The payment is recorded on the local order.
申请已登记，尚不代表到账。|The request is recorded. The money has not arrived yet.
没有付款。|No payment was made.
没有提交申请。|No request was submitted.
这笔没有办理。|This was not processed.
选择要退款的订单|Choose the orders to refund
目前没有可以退款的订单|None of your orders can be refunded right now
另外 {0} 笔现在不能退，查看原因|{0} more cannot be refunded now. See why
准备所选订单退款|Prepare selected refunds
取消选单|Cancel selection
已选 {0} 笔。这一步只准备申请，下一步逐笔确认。|{0} selected. This only prepares the requests; you confirm each one next.
参考资料|References
网页|Web
也查过|Also checked
查阅过|Checked
处理过程|How this was handled
还没轮到|not started
已选单|selected
完成|done
没查到|not found
没有办理|not processed
跳过|skipped
你取消了|cancelled by you
等你选择|waiting for your choice
等你确认|waiting for your confirmation
识别长期偏好|Look for lasting preferences
顾问分析|Advisor
撰写说明|Write explanation
读取订单|Read order
读取订单状态|Read order status
读取物流|Read shipment
读取付款|Read payment
核对退款资格|Check refund eligibility
检索资料|Search documents
浏览同类商品|Browse similar products
联网搜索|Search the web
准备办理|Prepare action
执行你的确认|Carry out your confirmation
读取系统帮助|Read system help
模型 · 输入 {0}，输出 {1}|Model · {0} in, {1} out
 · 重试 {0} 次| · {0} retries
总耗时|total time
次模型调用|model calls
token|tokens
输入 {0} token（其中 {1} 来自缓存），输出 {2} token。|{0} input tokens ({1} from cache), {2} output tokens.
传送带上的包裹|Parcels on a conveyor belt
开发者视图|Developer view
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
我记得这些，你可以随时改|What I remember, and you can change
偏好只影响回答方式和选购建议，不会触发付款或退款。|Preferences only shape answers and shopping advice. They never trigger a payment or refund.
正在使用|In use
还在观察|Still watching
需要你确认|Needs your decision
最近变更|Recent changes
还没有生效的偏好。可以在对话里说“请记住，以后先说结论再解释”，也可以在下面自己添加。|Nothing is in use yet. Say “remember to give the conclusion first” in the chat, or add one below.
类似的说法在一段时间内出现 {0} 次才会生效。你也可以现在就决定。|A habit takes effect after it comes up {0} times within a while. You can also decide now.
你说过：“{0}”|You said: “{0}”
从你 {0} 次类似的说法里总结：“{1}”|Learned from {0} similar messages: “{1}”
来自你手动保存的设置|From a setting you saved
你在这里设置的|You set this here
你最近 {0} 次提到的是“{1}”：{2}|You recently mentioned “{1}” {0} times: {2}
很久没有再提到，已经暂停使用。|You have not mentioned this for a long time, so it is paused.
换成“{0}”|Switch to “{0}”
保持不变|Keep as is
还是这样|Still right
不需要了|No longer needed
对，记住|Yes, remember it
不对|Not right
修改|Change
忘记|Forget
撤销|Undo
保存|Save
已保存。|Saved.
已忘记：{0}|Forgotten: {0}
自己添加一条|Add one yourself
类别|Category
例如：品牌A|For example: Brand A
例如：机械键盘|For example: mechanical keyboard
例如：耳机 500 元以内|For example: headphones up to 500 yuan
记住了|remembered
开始观察|started watching
改成了|changed to
确认了|confirmed
忘记了|forgot
撤销了上一次变更|undid the last change
什么话会被记住|What gets remembered
明确要求，立刻记住|A clear request is remembered at once
请记住，以后先说结论再解释。|Remember: always give the conclusion first, then explain.
只对这一次生效，不会保存|This applies once and is not saved
这一次请详细解释，不要保存成习惯。|Explain in detail this time. Do not save it as a habit.
忘记已经保存的|Forget something saved
忘记我的耳机预算。|Forget my headphone budget.
没有明说要记住的习惯会先观察；替别人提的要求不会记成你的偏好。|Habits you did not ask to save are watched first. Requests made for someone else are never saved as yours.
联系偏好|Contact preference
只保存在本地，系统没有连接短信或邮件，不会真的发通知。|Saved locally only. No SMS or email is connected, so nothing is sent.
希望怎样联系你|How should we contact you?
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
无线耳机|Wireless headphones
机械键盘|Mechanical keyboards
USB-C扩展坞|USB-C hubs
升降桌|Standing desks
台灯|Desk lamps
蓝牙音箱|Bluetooth speakers
笔记本支架|Laptop stands
1080p摄像头|1080p webcams
人体工学鼠标|Ergonomic mice
降噪耳塞|Noise-cancelling earbuds
电饭煲|Rice cookers
电热水壶|Electric kettles
空气炸锅|Air fryers
吸尘器|Vacuum cleaners
空气净化器|Air purifiers
保温杯|Insulated bottles
运动背包|Sports backpacks
瑜伽垫|Yoga mats
旅行箱|Suitcases
棉质床单|Cotton sheets
阅读灯|Reading lights
手工具套装|Tool sets
宠物食盆|Pet bowls
绘画套装|Art sets
园艺花盆|Planters
编号只允许1至64位字母、数字、下划线、短横线|IDs may only use 1 to 64 letters, digits, underscores and hyphens
没能准确理解这次请求。请写明订单号和想做的事，例如“查1002的物流”。|I could not work out this request. Include the order number and what you want, for example “track order 1002”.
偏好内容需为1至100个字符|A preference needs 1 to 100 characters
请先完成当前操作的确认或取消|Confirm or cancel the current step first
确认操作已变化|This step has already changed
模型服务拒绝了当前密钥，请检查 .env 中的 DEEPSEEK_API_KEY。|The model service rejected the API key. Check DEEPSEEK_API_KEY in .env.
模型服务账户余额不足，请充值后重试。|The model service account is out of credit. Top it up and try again.
模型服务繁忙，请稍后重试。|The model service is busy. Please try again shortly.
模型服务不接受本次请求，请换个说法重试。|The model service refused this request. Try wording it differently.
服务响应超时，请稍后重试。|The service took too long to respond. Please try again.
本次处理暂未完成，请稍后重试。|This could not be completed. Please try again shortly.'''.splitlines())


def english():
    return st.session_state.get('ui_language') == 'English'


def tr(text, *values):
    """按当前语言返回文案；{0}、{1} 由 values 填入。未收录的内容原样返回。"""
    template = EN.get(text, text) if english() else text
    return template.format(*values) if values else template
