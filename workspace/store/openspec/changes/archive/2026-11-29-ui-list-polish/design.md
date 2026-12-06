# design · ui-list-polish

## D1 去卡片化的实现口径：父容器承担分隔，行保持透明

行样式收敛为三种：**容器卡**（1px 发丝框+白底+4px 圆角，页面顶层信息单元）、
**分隔行**（透明底，行间 1px 分隔线由父容器 `divide-y divide-line` 或行自身
`border-b last:border-0` 承担，hover 只变 `surface-2` 面）、**展开态**（保留边界：
TaskCard 非紧凑模式展开后有题目区/操作区，需要边界感，维持盒式）。
TaskCard 以 `compact` prop 分叉行样式，非 compact 调用方（今日已作答、详情展开、
独立复用）零变化——这是「改样式不改行为」的关键约束。

## D2 列宽 880px

1080px 是表格时代习惯；阅读型信息流（任务行、训练行）在 880px 下每行 60-80 字符，
密度与呼吸感平衡。App.vue 单点改 `max-w-[880px]`，全站生效；仪表盘 4 列指标卡在
880px 下仍成立（每卡 ~200px）。

## D3 徽章降噪的判定规则

每行允许的着色元素 **至多 1 个**（verdict / 状态徽章 / 主 CTA 三选一）；其余量化
信息（难度、得分、轮次、时长）一律纯文本 muted；分类信息（类型、知识点）并入
副标题行文本。知识点 chips 是特例：它是「覆盖面」的空间信息，保留但去边框改
tinted 色底并截断 5 个（+N 兜底）。

## D4 边界与避让

* 不碰 TaskCard 展开态内部、判分区语义、`api.ts`；样式改动全部走 Tailwind class
  与既有 token，不新增 CSS 文件；
* `divide-y` 在 TransitionGroup 下安全（Vue3 移除节点时相邻兄弟边框自动重算）；
* 并行会话热区（api_wizard.ts / index.html / templates）不涉及。
