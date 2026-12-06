# tasks · per-user-model-config

## 1. 后端

- [ ] 1.1 tables.sql 增 `user_settings`（PK user_id+key）。验收：init_db 幂等、migrate()==[] 不破
- [ ] 1.2 runtime_config_service：user 层读写/三层逐字段解析（llm_settings(user_id)/mineru_settings(user_id)/mineru_enabled(user_id)）/打码 source=user|instance|env/`llm_settings_for_training`。验收：单测三层优先级+空配置不变
- [ ] 1.3 llm/client.py：complete 按 training_id 取属主配置贯通 _call_api/model_for/审计；answer_service 判分缓存键取属主解析模型。验收：单测（mock _call_api 捕获 settings，断言属主覆盖生效）
- [ ] 1.4 mineru_client：is_enabled/convert/ingest 透传 user_id；app.py 上传端点传 viewer.user_id。验收：单测按上传者判定启用
- [ ] 1.5 三端点 `/api/my/runtime-config` GET/PUT + mineru/test（登录即可）。验收：端点级测试（成员 200、匿名 401、打码、非法值 400）

## 2. 前端

- [ ] 2.1 api.ts：my 端点三调用 + source 枚举扩展。验收：build 通过
- [ ] 2.2 MeView：个人「模型接入」卡（人人可见）+「实例默认（管理员）」卡重命名 + 整页排版（label 左置网格/输入宽度/间距统一）。验收：build+截图（q1ng 管理员视角、q3ng 成员视角）

## 3. 收尾

- [ ] 3.1 全量 pytest + build + 重启 + 浏览器双角色验收 + record `20261129_feat_per-user-model-config.md` + 归档。验收：validate --all 不新增失败
