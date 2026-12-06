# wizard-ingest-gate Specification

## Purpose

TBD - created by archiving change detail-source-entry. Update Purpose after archive.

## Requirements

### Requirement: 向导写端点训练可见性校验

向导全部训练级端点（GET /clarify、POST /answer、/pace、/draft、/confirm、
/sources、/sources/file、/probe、/probe/grade、/activate、/path）SHALL 在读写前
执行训练可见性校验（`_guard_training`）：不可见训练 MUST 返回 403。
`POST /wizard/start` 创建属主为当前用户的新训练，MUST NOT 加训练级守卫。

#### Scenario: 他人训练写操作被拒

- **WHEN** 组织内 member 对不属于自己的训练调用 /sources、/probe 或 /activate
- **THEN** 返回 403，且不产生任何写入或 LLM 调用

#### Scenario: 属主操作不受影响

- **WHEN** 用户对自己的训练走完整向导流（澄清 → 资料 → 探测 → 激活）
- **THEN** 全部端点正常（既有行为不变）

### Requirement: 详情页资料来源管理入口

训练详情页「资料来源」签 SHALL 为可见用户提供添加资料能力（上传文件多选、粘贴
文本、网页 URL 三类，与向导同源端点），成功后列表即时刷新；存在「AI 读取中」
资料时 SHALL 每 3 秒自动拉取读取进度并在全部终态后停止（与向导一致），
徽章状态复用同一可视化映射。

#### Scenario: 详情页直接补传资料

- **WHEN** 用户在自己 confirmed 的训练详情页上传一份 md 文件
- **THEN** 资料入列并切片就绪（MinerU 未配置时同步解析），无需回向导

#### Scenario: 云端解析期间自动反馈

- **WHEN** 上传返回 pending（MinerU 启用）
- **THEN** 详情页每 3 秒拉取进度，全部终态后停止轮询
