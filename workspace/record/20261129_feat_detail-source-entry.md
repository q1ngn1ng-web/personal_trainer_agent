# 2026-11-29 · 详情页资料上传入口 + 向导端点可见性加固（detail-source-entry）

> 类型：feat + 安全修复 ｜ 对应 change：`detail-source-entry`（已实施）｜
> 用户拍板：三类来源全量对齐；题目溯源另立 `question-source-trace`

## 背景

confirmed 训练补传资料只能回向导；详情页资料签只读。**审计发现必修缺口**：向导
全部 11 个训练级端点（clarify/answer/pace/draft/confirm/sources/sources file/
probe/probe grade/activate/path）只有 `_require_user`，无训练可见性校验——任何
登录用户可对任意训练 id 加资料/触发探测/激活；per-user-model-config 落地后升级为
**代耗风险**（探测/出题按属主 key 计费，可被他人消耗）。

## 实施

- **安全前置**：11 个向导端点统一加 `_load_training_for(viewer, training_id)`
  （404 不存在 / 403 不可见，与详情读端点同口径）；`/wizard/start` 不加
  （创建属主为自己的新训练）；
- **详情资料签「添加资料」**：三 tab（文件多选逐个报结果/粘贴文本/URL）复用向导
  端点（`wizardApi.addSource/uploadSource`）；属主可见（isOwner）；成功后即时刷新；
- **pending 自动轮询**：3s 拉 ingest-progress（与向导同款：终态自停、卸载清理、
  逐份状态同步回 sources）；
- 资料徽章从「启用/停用」升级为 `sourceStatusView` 全状态（含知识点数/读取中/
  失败原因）——与向导、ingest-progress-gate 口径统一。

## 验证

- `tests/test_ingest_gate.py` +4 钉子：他人训练 sources/probe/activate/file 全 403、
  属主流 200；
- 浏览器：24 号（q1ng 属主 confirmed）添加资料卡三 tab 渲染、md 直传 →
  「已就绪 · N 个知识点」+ toast；144 号（q2ng 属主、q1ng 被分享者）正确**不**显示
  添加入口（isOwner=false 为预期行为）；
- 全量 pytest 基线内；build 通过。

## 纪律备注

- 鉴权缺口是存量问题（share-gate/member-invite 加固了详情读端点，向导写端点漏网）
  ——记录进面试素材「缺陷修复实战」候选；
- 144 的属主教训：验收前先核实训练属主（isOwner 语义），别把「正确拒绝」误判为 bug。
