# model_center 模块规范（模型中心）

> 目标：让平台管理员在页面上维护"可用的 AI 模型配置"，供后续的对话 / 自动化能力选用。
> 本期范围：**只做配置管理（增删改查 + 设为默认）**，暂不接入对话链路。

## 1. 数据表

```sql
models (
  id          VARCHAR(32)  PRIMARY KEY,   -- m + yymmddHHMMSS + 毫秒后 3 位
  name        VARCHAR(100) NOT NULL,      -- 名称（给用户看，如 "GPT-4"）
  provider    VARCHAR(50)  NOT NULL,      -- 接口类型（openai / anthropic / ...）
  model_code  VARCHAR(100) NOT NULL,      -- 模型代码（实际调用的 model id，如 gpt-4）
  base_url    VARCHAR(500) NOT NULL,      -- URL（接口 base_url）
  api_key     VARCHAR(500) NOT NULL,      -- Key（密钥）
  is_default  TINYINT(1)   NOT NULL,      -- 是否默认（同一 provider 最多一个）
  created_at  BIGINT       NOT NULL,      -- 毫秒时间戳
  updated_at  BIGINT       NOT NULL
)
```

- 表名 / 字段名一律 `snake_case`；时间戳用 BIGINT 存**毫秒**（与平台其它表一致）。
- `is_default` 的"每平台唯一"由 **service 层事务保证**（同一个 `provider` 下最多一行为 1），
  不用 DB 唯一索引（MySQL 不支持条件唯一索引）。

## 2. 接口契约

统一响应格式 `{ok, message, data}`，与前端 `api/http.js` 对齐。
所有接口都需要登录（`Authorization: Bearer <token>`）。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/models` | 列表（默认排在最前，其次按更新时间倒序） |
| GET | `/api/models/providers` | 接口类型下拉选项（前端下拉的数据源） |
| GET | `/api/models/{id}` | 详情 |
| POST | `/api/models` | 新增 |
| PUT | `/api/models/{id}` | 编辑 |
| DELETE | `/api/models/{id}` | 删除 |
| POST | `/api/models/{id}/default` | 设为默认（同一 provider 的其它记录自动取消默认） |

### 列表 / 详情返回的字段（驼峰，与前端一致）

```json
{
  "id": "m260924101530123",
  "name": "GPT-4",
  "provider": "openai",
  "modelCode": "gpt-4",
  "baseUrl": "https://api.openai.com/v1",
  "apiKeyMasked": "sk-***xxx",
  "hasApiKey": true,
  "isDefault": true,
  "createdAt": 1788852039363,
  "updatedAt": 1788852039363
}
```

## 3. 安全：Key 永不出现在响应里

- **列表 / 详情都不返回 `api_key` 明文**，只返回脱敏串 `apiKeyMasked`
  （规则：前 3 位 + `***` + 后 3 位；长度 ≤ 6 时只返回 `***`）。
- 编辑时前端不展示旧 Key。`PUT` 的 `api_key` 语义：
  - 传空字符串 / 不传 → **保持原 Key 不变**
  - 传的值等于当前 `apiKeyMasked` → 视为"没改"，保持原 Key 不变
  - 其它 → 覆盖写入新 Key
- 这条规则让"编辑时可重新输入 Key"成立，同时避免明文 Key 在前端往返。

> 已知局限：Key 在库里是明文存储。后续要做"连接测试"或多人协作时，
> 应升级为加密存储（后端解密后使用），本期不做。

## 4. 业务规则

- **接口类型**：`provider` 取值必须在内置白名单里（见 `service.PROVIDERS`），
  与 `chat/model_factory.py` 的 `_PROVIDERS` 对齐（openai / anthropic / dashscope /
  deepseek / moonshot / volcengine / gemini / xai / ollama / minimax）。
- **名称唯一**：同一时刻不允许两条 `name` 相同的记录（与 `project` 模块一致），
  重复时抛 `Conflict`。
- **设为默认**：在同一个事务里先把该 provider 下所有记录的 `is_default` 置 0，
  再把目标置 1 —— 保证"每平台最多一个默认"。
- **改 provider**：如果改到了另一个 provider，目标的 `is_default` 重算为
  "新 provider 下是否还没有默认"；有别的默认则置 0（不抢占）。
- **删除**：物理删除（模型配置没有历史引用，不需要软删）。

## 5. 错误处理

全部抛 `BizException` 子类，由 `middleware/error_handler.py` 转成 `{ok:false, message}`：

| 场景 | 异常 | 提示文案 |
|------|------|----------|
| 记录不存在 | `NotFound` | 模型不存在 |
| 名称重复 | `Conflict` | 模型名称「X」已存在 |
| provider 不在白名单 | `BizException` | 不支持的接口类型：X |
| 必填项为空 | `BizException` | 请输入模型名称 / 请选择接口类型 / 请输入模型代码 |
