// 使用说明书：与当前版本功能一致的手风琴式文档（设置页入口）
import { useState } from 'react'

function Section({ title, children, defaultOpen = false }:
  { title: string; children: React.ReactNode; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div className="border-b border-gray-100 last:border-0">
      <button onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between py-3 text-left text-sm font-semibold text-gray-800 hover:text-teal-700">
        <span>{title}</span>
        <span className="text-xs text-gray-400">{open ? '▲' : '▼'}</span>
      </button>
      {open && <div className="pb-4 text-[13px] leading-6 text-gray-600">{children}</div>}
    </div>
  )
}

function Tip({ children }: { children: React.ReactNode }) {
  return <div className="my-2 rounded-lg bg-teal-50 px-3 py-2 text-xs text-teal-700">{children}</div>
}

export default function HelpModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/50"
      onClick={onClose}>
      <div className="max-h-[92vh] w-[680px] overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
        onClick={(e) => e.stopPropagation()}>
        <div className="mb-2 flex items-center justify-between">
          <h1 className="text-xl font-bold text-gray-900">📖 Life Agent 使用说明书</h1>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600">✕</button>
        </div>
        <p className="mb-4 text-xs text-gray-400">
          与版本 0.10.x 功能一致 · 一个懂你生活的智能体：天气、穿搭、饮食、日程、周边、记忆
        </p>

        <Section title="一、快速上手（3 分钟）" defaultOpen>
          <p>1️⃣ 管理员给你一个<b>邀请码</b> → 右上角「注册」→ 填用户名、密码、邀请码，进入主界面。</p>
          <p>2️⃣ 左下角「⚙ 设置」→「模型与密钥」→ 填入你自己的大模型 API Key（推荐 DeepSeek：官网 platform.deepseek.com 注册 → 创建 Key → 充值 10 元可用很久）→ 填 Base URL <code>https://api.deepseek.com/v1</code>、模型名 <code>deepseek-chat</code> → 保存并启用。</p>
          <p>3️⃣ 右栏城市卡点「📍 定位我的位置」→ 浏览器授权 → 自动记录你所在城市。</p>
          <p>4️⃣ 直接对话：<code>今天天气怎么样</code> / <code>附近有什么好吃的</code> / <code>帮我记一下明天 15:00 开会</code>。</p>
          <Tip>⚠ 不配置模型 Key 时：天气、日程等数据功能可用，但 AI 对话、穿搭、菜谱生成不可用。</Tip>
        </Section>

        <Section title="二、对话与右栏面板">
          <p>中间是对话区，右侧是上下文面板——AI 的每个回答都基于面板里的实时信息：</p>
          <p>· <b>当前城市</b>：点「📍 定位我的位置」自动获取（精确定位 → IP 兜底 → 手动填写三级策略）；定位结果存入你的档案，是天气/餐厅/日程建议的地点依据。</p>
          <p>· <b>今日天气卡</b>：实况温度/体感/降水概率/风力/UV/AQI 空气质量 + <b>生活指数四宫格</b>（运动/洗车/穿衣/钓鱼/紫外线/旅游，官方等级）+ 未来 3 天预报 + 气象预警。说<code>这周天气如何</code>可查看。</p>
          <p>· <b>今日日程</b>：当天安排一览；<b>⏰ 即将到来</b>：2 小时内的事件倒计时提醒块。</p>
          <Tip>降水概率为按降水量分档的估算值；天气预报覆盖今天+未来 2 天。</Tip>
        </Section>

        <Section title="三、穿搭推荐">
          <p>说<code>今天穿什么</code>——AI 结合你的档案（身高体重、穿衣风格、忌讳颜色）、实时天气与官方<b>穿衣指数</b>生成推荐卡片，含风格定位与单品建议。</p>
          <p>建议前先去「个人档案」完善：身高体重决定厚度，风格决定搭配方向，忌讳颜色会被规避。</p>
        </Section>

        <Section title="四、饮食：菜谱与餐厅">
          <p><b>菜谱</b>：<code>晚上吃什么</code> → 结合你的饮食偏好/忌口/辣度/预算生成菜谱卡。说<code>我不吃辣了</code>这类话 AI 会更新档案并请你确认。</p>
          <p><b>附近餐厅</b>：<code>附近有什么好吃的</code> → 真实数据：评分、人均、营业时间、距离；卡片带 <b>导航</b>（高德）/ <b>电话</b> 按钮。</p>
          <p><b>反馈闭环</b>：卡片上点 <b>👍/👎</b>——👎 过的店自动从推荐中消失；再点一次可取消；所有评价在「个人档案 → 我的评价记录」可查看/取消。</p>
        </Section>

        <Section title="五、商场与景点">
          <p><b>购物中心</b>：<code>附近有什么购物中心</code> → 全城召回（可能含 3km 以外），高分优先；卡片带导航。</p>
          <p><b>商场内部店铺</b>：<code>利和广场有什么店</code> → 按商场查店铺明细（目前仅一线城市大商场有室内数据，小城市如实提示"暂无明细"）。</p>
          <p><b>景点</b>：<code>周末去哪玩</code> → 公园/景点推荐（开放时间来自真实数据）。</p>
        </Section>

        <Section title="六、日程管理（核心功能）">
          <p><b>录入</b>：对话里说<code>明天 15:00 和客户开会 在公司</code>（带地点会生成出发建议）；也可在「📅 日程」面板手动新增。支持<code>每周三晚上 7 点学日语</code>这类<b>每周重复</b>日程。</p>
          <p><b>冲突提醒</b>：新日程与已有日程时间重叠时，对话和面板都会提示"⚠ 与「XX」时间冲突"，由你决定是否保留。</p>
          <p><b>出发建议</b>：<code>帮我安排下明天</code> → 时间轴卡片，每个行程给出建议出发时间（重要事件预留 30 分钟缓冲）；出行方式按你的「常用通勤方式」偏好推荐，天气恶劣时自动排除步行/骑行。</p>
          <p><b>导入/导出</b>：日程面板支持导入 ics 日历文件 / CSV / 粘贴文本；「导出日历」按钮可把日程导出为 ics 导入手机日历。</p>
        </Section>

        <Section title="七、长期记忆（越用越懂你）">
          <p>对话中你提到的<b>偏好、经历、约定</b>（如"我不吃辣""这周六约了人吃饭"）会被自动提炼沉淀为长期记忆（攒够 6 条用户消息才触发一次，用轻量模型处理）。</p>
          <p>记忆在后续对话中被自然引用——AI 会记得你的口味、习惯和约定。设置页「长期记忆」区可查看每条记忆并随时删除；个人档案是你显式设置的，优先级永远高于自动记忆。</p>
        </Section>

        <Section title="八、个人档案">
          <p>左下角「👤」打开。字段：性别、年龄、身高体重、穿衣风格、忌讳颜色、饮食偏好、忌口/过敏、辣度、预算、健康目标、<b>所在城市</b>、常用通勤方式、作息时间；外加一段自由文本补充。</p>
          <p>档案越完整，建议越贴身。支持「导出 JSON」备份；「清空档案」不可恢复，慎用。定位结果（城市/区县/坐标）也存在档案里，手动改城市会自动清掉旧坐标。</p>
        </Section>

        <Section title="九、隐私与安全">
          <p>· 数据<b>按账号硬隔离</b>：你的日程、对话、记忆、评价，其他用户不可见；</p>
          <p>· 密码单向哈希存储，管理员也无法查看；</p>
          <p>· 模型调用走<b>你自己配置的服务商</b>，对话内容不经部署方；</p>
          <p>· 全程 HTTPS 加密传输；定位数据只存城市/区县文案与坐标，随时可清除；</p>
          <p>· 完整政策见 <code>/privacy.html</code>。</p>
        </Section>

        <Section title="十、常见问题">
          <p><b>Q：发消息显示"网络异常"或 AI 不回复？</b> → 多半没配模型 Key 或 Key 无效。到设置页「模型与密钥」用"测试"按钮验证连通。</p>
          <p><b>Q：天气卡数据缺失？</b> → 数据源瞬时故障，几分钟内重试；持续缺失请联系管理员。</p>
          <p><b>Q：定位按钮失败？</b> → 需在浏览器允许位置权限；失败会自动退回 IP 定位，再不行去档案手动填城市。</p>
          <p><b>Q：忘记密码？</b> → 联系管理员重置。</p>
          <p><b>Q：推荐里有不喜欢的店？</b> → 点 👎 即可，之后不再推荐。</p>
        </Section>

        <div className="mt-4 text-center text-xs text-gray-300">Life Agent v0.10.x · 让生活有条理</div>
      </div>
    </div>
  )
}
