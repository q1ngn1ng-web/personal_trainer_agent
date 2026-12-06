# design · per-user-model-config

> 对应 ADR-0027（按训练属主解析 + 三层回落）。

## D1 存储：user_settings 新表

```sql
CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    value TEXT,
    updated_at DATETIME,
    PRIMARY KEY (user_id, key)
);
```

键名与实例层完全一致（`llm.api_key/...`、`mineru.*`）——同一套白名单与校验器复用。
**新表 = 零迁移风险**（init_db 的 IF NOT EXISTS 直接建，`migrate()` 幂等断言不破）。

## D2 解析链：逐字段独立三层 + 训练属主口径

逐字段独立解析 `user > instance > env`（用户只配 model 时，key 仍可来自实例/env）。
LLM 调用解析锚点 = **训练属主**：`complete(prompt, vars, training_id=T)` →
`owner = trainings.owner_user_id(T)` → `user_settings(owner)`。选择属主而非
acting-user 的理由：

1. 全部训练内 LLM 调用（澄清/探测/出题/判分/解析/校准/小结）天然带 training_id，
   属主口径**零调用方改动**；acting-user 需要跨 15 个 service 调用链传递或引入
   contextvar（BackgroundTasks/线程池下可见性脆弱）；
2. 语义正确：训练是属主的资产，消耗属主的额度；分享副本/作业接受在克隆时已把
   owner 写为接受者（plan-sharing/member-invite 既有口径）；
3. 后台任务（pregenerate 等）无 viewer 也解析正确。

无 training_id 的调用（如有）回落实例默认 → env，不引入请求级上下文。
`llm_settings_for_training(training_id)` 为唯一解析入口，client 与 answer_service
（判分缓存键）共用——同属主同键，属主换配置后缓存键自动变化=失效重判（grading_cache
既有语义）。

## D3 端点分层与打码

* `GET/PUT /api/my/runtime-config`、`POST /api/my/runtime-config/mineru/test`：
  **登录即可**（`_require_user`），只读写自己的 user_settings；
* 既有 `GET/PUT /api/runtime-config`、`POST /api/runtime-config/mineru/test`：
  语义收敛为「实例默认」，门禁不变（管理员/引导期规则）；
* 打码 source 枚举扩展：`user`（本人 user_settings）/ `instance`（app_settings）/
  `env` / `none`；个人卡展示生效值（三层解析结果）与来源，明文永不回传。

## D4 「我的」页排版

* 表单统一 **label 左置网格**（`grid-template-columns: 150px minmax(0,1fr)`），
  输入框最大宽 420px，分区标题（模型接入 / MinerU 云解析）+ 说明行；
* 卡片顺序：个人「模型接入」（人人可见）→「实例默认（管理员）」（既有门禁，标题
  明确兜底定位）；保存按钮右对齐；
* 页面级：卡片间距统一 16px、profile 卡紧凑化——不改信息架构。

## D5 边界与避让

* 判分区零接触（grading_cache 键口径不变，只是模型名来源变了——语义与 ADR-0026
  「换模型自动失效重判」一致）；
* 并行会话热区不涉及；前端只动 MeView + api.ts 追加；
* 既有实例级行为逐字节保留（空 user_settings 时三层解析退化为 instance>env，
  即上一轮口径）。
