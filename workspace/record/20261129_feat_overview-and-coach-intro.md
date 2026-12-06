# 2026-11-29 · 资料总览可查看内容与归属 + 「训练教练」介绍弹层（overview-and-coach-intro）

> 类型：feat ｜ 对应 change：`overview-and-coach-intro`（已实施）｜ 用户反馈两项：
> 总览无法查看资料/归属训练；问号按钮不知道是什么

## 实施

- **总览 payload**：`sources_overview` 每组（checksum 聚合）附 `source_ids` +
  `sample_source_id`；
- **内容端点**：`GET /api/sources/{id}/content`——标题/类型/解析状态/切片数/快照
  原文（20000 字截断+truncated 标记）；可见性走 `can_view_source` 三档（不可见
  403 不泄露原文）；
- **总览行点击弹层**：原文滚动区（pre 52vh）+ 所属训练 chips（**可点击跳转**对应
  训练详情）；空态文案改诚实口径（「当前可见的训练还没有导入资料——进训练详情页
  『资料来源』可上传（多账号时注意当前登录账号的可见范围）」）；
- **训练教练弹层**：问号按钮（原只有 title 悬停）点击 → 介绍层——定位一句话 +
  六步链路（澄清/资料/探测/路径/每日/达标）+ 信任设计三条（出题可溯出处 /
  判分=要点清单×规则层 / 数据本地+key 自持）。

## 验证

- `tests/test_ingest_gate.py` +3：content 端点属主 200+截断标记、他人 403、
  overview 组聚合字段（source_ids/sample_source_id）；
- 浏览器：介绍弹层六步+信任设计渲染；q1ng 视角总览行点击 → 原文弹层 → 所属训练
  chip 跳详情；全程零 page error；
- 全量 pytest 基线内（479+3）；build 通过。

## 纪律备注

- 用户看到的「0 份」是**账号可见范围问题**（q2ng 名下训练无资料），不是聚合 bug
  ——空态文案已按此改写，明确提示多账号可见范围；
- 现有 ui-shots 验收脚本的资料行选择器依赖「被引用于」文案——改文案时注意同步。

## 追加批次（同日）：总览三类区分（用户拍板）

用户反馈延续：「q2ng 下面应该还有 redis 的那个吧」+ 要求总览按三种资料区分。
数据事实修正：q2ng 名下实际有两个训练（144「Redis 面试考点讲清训练」0 资料、
151 MySQL 0 资料）——前一轮记录漏了 144，已修正；两个都无资料且无任何分享记录，
0 份仍是可见性口径的正确结果。

- **后端**：`sources_overview` 组 trainings 附 owner/visibility；端点层逐组算
  `relations`（mine=属主 / public=组织内公开 / shared_with_me=其余可见即被分享；
  同文档多训练可多属；个人模式全归 mine）；
- **前端**：总览卡分类筛选 tabs（全部/我的/分享给我/公开的，带计数），分类专属
  空态文案；
- **测试**：TestOverviewRelations——属主 mine、他人对私有不可见、specific 分享后
  shared_with_me、改组织公开后 public（specified 分享需属主有组织资格+收件人是
  本组织成员——member-invite 口径，测试内建组+插 membership）；
- 主规格补「资料总览按三类区分」需求（2026-11-29 追加批次标注）；
- 浏览器：tabs 计数/筛选/专属空态/原文弹层全过；全量 pytest 基线内。
