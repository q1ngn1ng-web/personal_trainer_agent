# tasks · ui-list-polish

## 1. 列宽与列表去卡片化

- [x] 1.1 App.vue 内容列 max-w 1080→880。验收：截图对比（四页列宽生效无断裂）
- [x] 1.2 TaskCard compact 行无边框透明化（展开态/非紧凑零变化）。验收：今日页 19 行分隔线呈现 + hover 变面
- [x] 1.3 TodayView 组内行 divide-y；TrainingsView 单容器分行（hover 变面）；DashboardView 单容器分行。验收：三页截图对比

## 2. 徽章降噪

- [x] 2.1 TaskCard compact 右侧「第N轮」+「15′」两胶囊合为一行纯文本。验收：截图（右侧纯文本 `第4轮 · 15′`）
- [x] 2.2 TrainingDetailView 路径行（训练路径+完整计划两处）：类型/难度徽章并入副标题、得分改纯文本（仅 verdict 着色）。验收：截图（行右侧仅「通过」着色）
- [x] 2.3 DashboardView chips 截断 5 个+tinted 无边框。验收：截图（+7/+3 兜底）

## 3. 收尾

- [x] 3.1 build（3.79s）+ 静态 dist 即改即生效 + 全量 pytest（464 passed 基线内，纯前端回归保险）+ 前后截图对比四页 + record + 归档。验收：validate --all 不新增失败
