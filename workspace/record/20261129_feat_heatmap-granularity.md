# 2026-11-29 · 训练热力放大紧挨铺满 + 悬停小窗（训练/知识点/题粒度）

> 类型：feat（仪表盘热力，用户三项拍板：格子大、挨着、悬停小窗）｜ 纯增量无新 change
> （UI 反馈批 + daily_activity 数据粒度扩展，record 申报）

## 用户诉求

仪表盘「训练热力」格子太小、中间空一大片；悬停希望有小窗显示「这一天练完了几个
训练、几个知识点、几道题」。

## 实施

- **数据粒度**：`daily_activity` 扩展为 `{date, count, trainings, knowledge_points}`
  ——`COUNT(DISTINCT training_id)` + 经 question_bank (training_id, item_key) join
  的 `COUNT(DISTINCT knowledge_point)`（无题库回指的尝试不计入知识点）；零天补 0
  口径不变；可见性过滤（空集=全 0）不变；
- **窗口**：dashboard 的热力窗口 91 天 → **182 天（半年 26 周）**——格子 31px 才
  能既「大」又「铺满卡片不留空」（8 周窗口会把格子撑到 104px 方块，13 周只有
  11px 挤在左边，均已试过否决）；
- **样式**：`grid-auto-columns: 1fr` + `aspect-ratio: 1/1` + **gap 1px**（紧挨发丝
  分隔）；图例格子固定 13px（第一版图例跟着 1fr 爆成 190px 色块，补
  `heat-legend-cell` 修）；
- **悬停小窗**：mouseenter 定位的 fixed 弹层（墨底白字）——「M月D日 · 练了 X 个
  训练 · Y 个知识点 · Z 道题」，零题日显示「当天没有练习记录」；替代原 title
  原生提示；网格 mouseleave 统一收起。

## 验证

- 单测 +2：daily_activity 新粒度（2 题/1 训练/2 知识点、零天补 0、空集过滤）；
- 浏览器：网格 838×225 铺满卡片、单格 31×31、图例 13px、悬停「11月18日 · 练了
  1 个训练 · 4 个知识点 · 6 道题」真实数据渲染、零 page error；
- 全量 pytest 基线内（486 passed）。

## 纪律备注

- 冒烟脚本两次踩时区坑：practice_attempts.created_at 存 **UTC**，冒烟数据要插
  `datetime('now')` 而不是 `datetime('now','localtime')`（分组里的 'localtime'
  修饰符只做一次转换）；
- 窗口从 13 周改半年——「练过的日子更早也能看到」，与学习节奏长期留痕的产品语义
  一致（已在 Badge 文案体现「近半年」）。

## 追加批次（同日）：质感软化（用户反馈「太死太硬」）

用户想要圆角、柔和触感、悬停微放大——对应前端术语：border-radius /
hover transform: scale + transition（微交互 micro-interaction）/ 低饱和色阶 +
ease-out 缓动。

- 格子 `border-radius: 6px`（30px 格配 6px 圆角），间距 1px→2px 给圆角呼吸位；
- **悬停微交互**：`transition: transform/filter 150ms ease-out` +
  `scale(1.18)` + `brightness(0.94) saturate(1.15)`（实测 30→36px），z-index 抬升
  防邻格裁切；
- **色阶柔和化**：四档 alpha 降档提亮（0.22/0.40/0.62），l4 从链接蓝统一到青绿
  家族 #35a392（原 l4 用 --color-primary 蓝，与青绿阶梯撞色）；暗色档同步微调；
  图例格圆角 2→4px；
- 纯 CSS 变更零后端；浏览器实测 scale 生效（30→36px）+ 小窗正常 + 零 page error；
  dashboard 单测通过（CSS 不涉后端口径，未重跑全量）。
