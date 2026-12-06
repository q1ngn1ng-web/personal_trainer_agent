# overview-and-coach-intro Specification

## Purpose

资料总览从「元数据列表」升级为可查看原文与归属训练的入口；产品自我介绍
（训练教练是什么）获得可发现的弹层入口。

## Requirements

### Requirement: 资料总览可查看内容与归属

资料总览每组（checksum 聚合）SHALL 附带组内来源 id；行点击 SHALL 打开弹层展示
该资料快照原文（超长截断并标注）与所属训练；所属训练 SHALL 可点击跳转到对应
训练详情。内容获取端点（GET /api/sources/{id}/content）MUST 复用资料可见性
三档口径，不可见来源 MUST 返回 403。

#### Scenario: 总览行查看原文

- **WHEN** 用户点击资料总览中某份资料
- **THEN** 弹层展示该资料快照原文与类型/切片数等元信息

#### Scenario: 跳转所属训练

- **WHEN** 用户点击弹层中的所属训练 chip
- **THEN** 跳转到该训练详情页

#### Scenario: 不可见来源拒绝

- **WHEN** 用户请求不属于自己的私有来源的内容
- **THEN** 返回 403，不泄露原文

### Requirement: 资料总览按三类区分（2026-11-29 追加批次）

资料总览的每组来源 SHALL 附带 `relations` 分类（mine=我的训练资料 /
shared_with_me=别人分享给我的 / public=组织内公开的；同一文档出现在多个训练时
可同时属于多类；个人模式全部归 mine），前端 SHALL 提供按类筛选（含计数），
分类为空时 SHALL 给出该类专属的空态提示。

#### Scenario: 分类计数与筛选

- **WHEN** 用户查看资料总览并切换「我的 / 分享给我 / 公开的」筛选
- **THEN** 列表按 relations 过滤，tab 上有各类计数，空类显示专属提示

#### Scenario: 分享与公开的归属判定

- **WHEN** 训练被 specific 分享给某成员或设为组织内公开
- **THEN** 该成员总览中对应资料组的 relations 分别为 shared_with_me / public

### Requirement: 训练教练介绍入口

rail 底部的「?」按钮 SHALL 可点击并弹出产品介绍弹层：定位一句话、六步核心链路
（目标澄清 → 资料来源 → 理解边缘探测 → 训练路径 → 每日训练 → 测验达标）、
信任设计说明（出题可溯出处 / 判分=要点清单×规则层 / 数据本地+key 自持）。

#### Scenario: 弹层可发现可关闭

- **WHEN** 用户点击 rail 底部问号按钮
- **THEN** 弹出介绍弹层，可点击遮罩或关闭按钮退出
