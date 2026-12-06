# tasks · knowledge-point-extraction

> **backlog 未排期**——以下任务全部未开工，实施前按 design D5 冲突避让清单
> 重新核对代码现实，并按当时代码现实重排顺序。

## 0. 前置

- [ ] 0.1 重新拍板 What Changes（草案落在 2026-11-29，实施前需用户确认范围：是否含质量标注可选档）
- [ ] 0.2 建表迁移（knowledge_points 表，迁移三件套核对）。验收：init-db 幂等、foreign_key_check=0
- [ ] 0.3 抽取 prompt + schema 注册（PROMPT_REGISTRY/SCHEMA_REGISTRY）。验收：stub 与真实模型双路 JSON 校验通过

## 1. 后端

- [ ] 1.1 per-source 异步抽取任务（复用 BackgroundTasks 模式，状态机规则层管）。验收：单测 pending→ok、失败→回落口径标注
- [ ] 1.2 合并去重与噪声过滤规则层。验收：单测同名归一、页眉/链接行过滤
- [ ] 1.3 ingest-progress 端点分列解析/抽取进度 + 回落标注。验收：端点级测试
- [ ] 1.4 build_knowledge_points 数据源切换 + 表空回落。验收：单测两口径互斥不混用
- [ ] 1.5 探测 prompt 消费质量标注（可选档，默认关）。验收：单测标注存在时参考答案不照抄
- [ ] 1.6 用户剔除/合并编辑端点（规则层落库）。验收：端点级测试 + 剔除后探测不覆盖

## 2. 前端

- [ ] 2.1 知识点清单消费表数据 + 剔除/合并交互。验收：build 通过 + 浏览器实测
- [ ] 2.2 进度展示两阶段文案。验收：浏览器实测

## 3. 收尾

- [ ] 3.1 全量回归 + build + 重启 + record + 归档回填 Purpose（四件套闭环）
