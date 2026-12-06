# design · runtime-model-config

> 对应 ADR-0026 姊妹决策：配置热生效走「调用时现读」，不引入进程级缓存。

## D1 解析层：一个服务收口，调用侧零状态

`runtime_config_service` 提供两个解析函数（每次调用现读 app_settings + env）：

```python
def llm_settings() -> dict   # {api_key, base_url, model}   db 覆盖 > env > 默认
def mineru_settings() -> dict  # {token, base_url, model_version} 同上
def mineru_enabled() -> bool  # enabled 覆盖('true'/'false') > 「凭据齐备即启用」既有口径
```

`src/llm/client.py` 的模块常量 `DEEPSEEK_*` 保留（作为 env 兜底快照与向后兼容导入面），
`_call_api` / `model_for` / 审计载荷改走解析函数；`answer_service` 判分缓存键改用
解析模型名（DB 未覆盖时与原常量同值，缓存键不变；覆盖后换模型自动失效重判——
grading_cache 设计语义本就如此）。**不做**进程内 TTL 缓存：SQLite 本地读 µs 级，
热生效价值远大于每次一查。

## D2 写入校验与白名单

PUT 只接受白名单键；值规则：base_url 必须 `^https?://`；model/model_version 非空
（model_version ∈ {vlm, pipeline}）；enabled 仅 'true'/'false'；key/token 非空字符串；
**空串=清除该覆盖**（回落 env）。非法值 400 带原因。明文只在写入与调用侧出现，
GET 视图打码（configured + 末 4 位 hint + source: db/env）。

## D3 权限：个人模式放行、组织内管理员-only、无管理员组织的引导期放行

配置是实例级全局数据，不能让组织成员随意改：`_require_config_manager` = 已登录且
（org_id 为空【个人模式】或 role ∈ {admin, org_admin}）。**引导期规则**：组织内
尚无任何 active 管理员时 member 也放行——个人时代遗留的默认组织（如本机 org 1）
全员是 member，按严格口径配置入口永远无人可达（死局）；一旦出现首位管理员即收回。
前端卡片可见性以 GET 成败为准（403 即隐藏），不在前端复刻角色推断。

## D4 MinerU 测活：真链路探针

`probe_connection()` 构造 1 页最小合法 PDF → 走 `convert_to_markdown` 完整流程
（申请上传链接→PUT→轮询→下载 full.md），轮询上限缩到 60s；ok=false 时带
MineruError 原因。不做「只 ping 不鉴权」的假测活——凭据错误只有在真实提交时才暴露。

## D5 前端：预设是糖、字段是真相

预设下拉（DeepSeek/MiniMax/DashScope 兼容/Kimi/GLM/OpenAI/OpenRouter）只做
「选中即填 base_url+模型建议」的表单糖，存储层只有三个真实字段（key/地址/模型）——
切换厂商=改两个字段，无 preset 持久化键。每个字段显示来源徽章（db/env/未配置），
key 输入框 type=password 且 placeholder 显示打码 hint。
