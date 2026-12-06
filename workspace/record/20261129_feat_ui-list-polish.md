# 2026-11-29 · 列表去卡片化 + 徽章降噪（ui-list-polish，视觉基本功第一批）

> 类型：feat（纯前端零后端）｜ 对应 change：`ui-list-polish`（已实施）｜ 两项拍板（色彩=纸面风补 moment 后置；节奏=先做①②看效果）

## 背景

用户再次表达「还是有点难看」。基于六视图截图审计（today/trainings/dashboard/detail/
login/wizard）诊断出六个系统性问题，本轮吃掉影响最大的两个：

1. **「一白到底」层次坍塌**——所有行都是独立白框（今日页 19 框、仪表盘 7 卡每卡
   内嵌 8 徽章+8 chip 框），框里有框；
2. **徽章泛滥**——详情行右侧 4-5 胶囊、今日行 2 胶囊，页面像表格导出物。

## 实施

- **列宽**：App.vue 内容列 `max-w-[1080px]` → `max-w-[880px]`（全站生效）；
- **TaskCard**：compact 行改无边框透明（`divide-y` 由父容器承担分隔线），右侧
  「第N轮」+「15′」两胶囊合一行纯文本；展开态/非紧凑模式零变化（D1 关键约束）；
- **TodayView**：组内任务行 `gap-2` → `divide-y divide-line`；
- **TrainingsView**：7 个训练行从独立 `card` 改为单容器 `padding:0` + 行
  `border-b last:border-0 hover:bg-surface-2`；
- **DashboardView**：训练卡同样单容器分行；知识点 chips 截断 8→5、去 1px 边框改
  tinted 色底（covered=ok-weak 绿底 / 未覆盖=surface-2 灰底）+「+N」兜底；
- **TrainingDetailView**：训练路径行 + 完整计划阶段行——「类型/难度」徽章并入副标题
  文本（`知识点 · 练习 · 难度 3`）、得分徽章改纯文本，**行右侧只留 verdict 一个
  着色徽章**（去练习 CTA 保留）。

## 降噪判定规则（design D3，后续批次沿用）

每行着色元素至多 1 个（verdict / 行状态 / 主 CTA 三选一）；量化信息一律纯文本
muted；分类信息并入副标题；知识点 chips 特例保留但 tinted+截断。

## 验证

- build 3.79s 通过；静态 dist 即改即生效（SPA FileResponse 直读磁盘，无需重启）；
- 截图对比四页（playwright，1440×900）：今日 19 行分隔线呈现、训练/仪表盘单容器
  分行、详情行右侧仅 verdict 着色、chips 5+兜底、880px 列宽无布局断裂；
- 全量 pytest（纯前端回归保险）：464 passed 基线内。

## 后续（用户手验后拍板）

③ Tabs/Stepper/登录切换现代化（下划线 tab/分段控件/圆点连线）；
④ 强调色 moment（rail 激活指示、统计数字、进度着色）+ 细节清理（登录页默认蓝链、
过期横幅改 warn、仪表盘红色「删除训练」进 ⋯ 菜单）。
