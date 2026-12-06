# tasks · question-source-trace

## 1. 后端

- [x] 1.1 `questions_overview` payload 附 `sources`（一次 join 聚合）+ plan-items 载荷附 `source_docs`。验收：单测断言来源聚合与无回指标记
- [x] 1.2 `GET /api/chunks?ids=…`（可见性过滤）。验收：端点级测试（可见 200、不可见 403）

## 2. 前端

- [x] 2.1 题库总览出处 chips + 查看出处弹层（切片原文）。验收：build+浏览器实测（144 号训练有题有回指）
- [x] 2.2 TaskCard 展开态出处行 + 无回指诚实提示。验收：浏览器实测

## 3. 收尾

- [x] 3.1 全量 pytest + build + record + 归档。验收：validate --all 不新增失败
