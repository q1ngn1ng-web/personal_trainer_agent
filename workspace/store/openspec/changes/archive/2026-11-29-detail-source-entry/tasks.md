# tasks · detail-source-entry

## 0. 安全前置

- [x] 0.1 向导 11 个训练级端点加 `_guard_training`。验收：端点级测试（他人训练 403、属主 200）

## 1. 前端

- [x] 1.1 详情资料签「添加资料」：三 tab（文件多选/粘贴/URL）+ 逐文件结果 + 即时刷新。验收：build+浏览器实测
- [x] 1.2 pending 3s 自动轮询（终态自停、卸载清理）+ sourceStatusView 徽章。验收：浏览器实测（本地同步解析路径）

## 2. 收尾

- [x] 2.1 全量 pytest + build + record + 归档。验收：validate --all 不新增失败
