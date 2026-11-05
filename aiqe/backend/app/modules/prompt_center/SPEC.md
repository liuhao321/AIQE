# prompt_center 模块规范（提示词中心）

> 目标：让平台管理员在页面上维护**常用的系统提示词**（如"接口执行""用例生成"等），
> 供后续的对话 / 自动化能力按名称引用。
> 本期范围：**只做提示词管理（增删改查）**，暂不接入对话链路。

## 1. 数据表

```sql
prompts (
  id          VARCHAR(32)  PRIMARY KEY,   -- p + yymmddHHMMSS + 毫秒后 3 位
  name        VARCHAR(100) NOT NULL,      -- 提示词名称（全局唯一）
  content     LONGTEXT     NOT NULL,      -- 提示词正文
  created_at  BIGINT       NOT NULL,      -- 毫秒时间戳
  updated_at  BIGINT       NOT NULL
)
```

- 表名 / 字段名一律 `snake_case`；时间戳用 BIGINT 存**毫秒**（与平台其它表一致）。
- 建表语句写在 `backend/init_db.sql`；后端启动时 `app/db/ensure_schema.py` 会
  自动补建缺失的表（**只建表、不动业务数据**），无需手工执行 `init_db`。
- 提示词是**平台级**的，不按项目隔离 —— 与「模型中心」口径一致（见 §4）。

## 2. 接口契约

统一响应格式 `{ok, message, data}`，与前端 `api/http.js` 对齐。
所有接口都需要登录（`Authorization: Bearer <token>`）。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/prompts` | 列表（按更新时间倒序） |
| GET | `/api/prompts/{id}` | 详情 |
| POST | `/api/prompts` | 新增 |
| PUT | `/api/prompts/{id}` | 编辑 |
| DELETE | `/api/prompts/{id}` | 删除 |

### 请求体字段（**snake_case**，与 Pydantic schema 一致）

```json
{ "name": "接口执行", "content": "你是一个接口测试助手……" }
```

> ⚠️ 请求体用 snake_case、响应体才用 camelCase。Pydantic v2 会**静默忽略**
> 未声明的字段，所以前端按驼峰发请求体会得到 200 但行为全错。

### 列表 / 详情返回的字段（**camelCase**，与前端一致）

```json
{
  "id": "p260924101530123",
  "name": "接口执行",
  "content": "你是一个接口测试助手……",
  "contentSummary": "你是一个接口测试助手……",
  "createdAt": 1788852039363,
  "updatedAt": 1788852039363
}
```

- `content` 返回完整正文（编辑弹窗直接回填）。
- `contentSummary` 是正文压成单行的摘要（折叠空白 + 超过 60 字截断加 `…`），
  供列表页「内容摘要」列展示。

## 3. 业务规则

- **名称唯一**：不允许两条 `name` 相同的记录，重复时抛 `Conflict`；
  编辑时改成别的已存在的名称同样报冲突。
- **必填**：名称（≤100 字）与内容（≤50000 字）都不能为空；只传空白字符视为空。
- **校验放在 service 层**（不在 Pydantic schema 层）：
  `middleware/error_handler.py` 把通用字段名 `name` 翻译成「姓名」（用户模块专用），
  schema 层报错会变成「姓名长度不能少于 1 个字符」这种错位提示；
  service 层可以给出「请输入提示词名称」这种准确文案。
  schema 只保留类型声明（`str`），字段全部给默认值 `""`，
  缺失字段会走到 service 的非空校验，而不是 422。
- **编辑**：只更新请求体里传了的字段（`exclude_unset`）；`updated_at` 随编辑刷新。
- **删除**：物理删除（提示词没有历史引用，不需要软删）。
- **列表排序**：`updated_at DESC, created_at DESC` —— 刚改过的排最前。

## 4. 作用域：平台级，不按项目隔离

提示词是"平台常用的系统提示词"，多个项目共用一份；
接口**不接受** `projectId` 参数（与 `model_center` 一致）。
如果将来要按项目隔离，再加 `project_id` 列 + 查询条件即可。

## 5. 错误处理

全部抛 `BizException` 子类，由 `middleware/error_handler.py` 转成 `{ok:false, message}`：

| 场景 | 异常 | 提示文案 |
|------|------|----------|
| 记录不存在 | `NotFound` | 提示词不存在 |
| 名称重复 | `Conflict` | 提示词名称「X」已存在 |
| 必填项为空 | `BizException` | 请输入提示词名称 / 请输入提示词内容 |
