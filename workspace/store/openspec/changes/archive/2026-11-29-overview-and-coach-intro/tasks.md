# tasks · overview-and-coach-intro

## 1. 后端

- [x] 1.1 `sources_overview` payload 附 `source_ids`/`sample_source_id`。验收：单测聚合字段
- [x] 1.2 `GET /api/sources/{id}/content`（can_view_source 口径 + 20000 字截断）。验收：端点级测试（属主 200、他人 403、截断标记）

## 2. 前端

- [x] 2.1 总览行点击弹层（原文滚动 + 所属训练 chips 可跳转）+ 空态诚实文案。验收：build+浏览器实测
- [x] 2.2 App.vue 问号按钮介绍弹层。验收：浏览器实测

## 3. 收尾

- [x] 3.1 全量 pytest + build + record + 归档。验收：validate --all 不新增失败
