# skill_center 模块规范（Skill 中心）

> 目标：让用户在页面上管理**当前项目工作空间**下的技能包（Skill）。
> 本期范围：**列表 / 新增 / 删除 / 查看 / 上传技能包**，暂不做详情编辑。

## 1. 存储约定

Skill **正文不落数据库**，存在项目工作空间的文件系统里：

```
<project.workspace_path>/.aiqe/skills/
  └── <skill-name>/          # 每个 Skill 一个独立目录（目录名 = Skill 名称）
        └── SKILL.md          # 技能说明文件（YAML frontmatter + Markdown 正文）
        └── (可选)其它附属文件
```

- `.aiqe` 是 AIQE 平台在项目工作空间下的约定目录，与 `huace-test-runner --skills-dir .aiqe\skills` 对齐。
- Skill 名称即目录名 → 后端严格校验（禁 `.` / `..` / 路径分隔符 / Windows 保留字符，长度 1-100）。
- SKILL.md 格式（Claude Code 技能同款）：

  ```markdown
  ---
  name: my-skill
  description: 一句话说明这个技能做什么
  ---

  # 正文 …
  ```

### 1.1 数据库里不存 Skill

Skill **不落数据库** —— 运行时（AgentScope）读的是工作空间里的文件，文件是权威数据源。

需要记录「绑了哪些 Skill」时，写在**智能体中心**的 `agent_configs.skills` 字段里
（JSON 数组字符串，见 `agent_center/SPEC.md`）。

## 2. 接口契约

统一响应格式 `{ok, message, data}`，与前端 `api/http.js` 对齐。
所有接口都需要登录（`Authorization: Bearer <token>`）。
所有接口都按 `projectId` 定位工作空间 → **天然项目隔离**：切项目即看到那个项目的 Skill。

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/skills?projectId=xxx` | 列表（卡片数据） |
| GET | `/api/skills/{name}?projectId=xxx` | 详情（正文 / 全文 / frontmatter） |
| POST | `/api/skills?projectId=xxx` | 新增（建目录 + 生成 SKILL.md） |
| PUT | `/api/skills/{name}?projectId=xxx` | 保存（改说明 + 正文，写回 SKILL.md） |
| DELETE | `/api/skills/{name}?projectId=xxx` | 删除（整个 Skill 目录） |
| POST | `/api/skills/upload?projectId=xxx` | 上传技能包（multipart/form-data，字段名 `file`） |

### 列表 / 详情返回的字段（驼峰，与前端一致）

```json
{
  "name": "login-case-gen",
  "description": "根据需求生成登录测试用例",
  "updatedAt": 1788852039363,
  "path": ".aiqe/skills/login-case-gen",
  "hasSkillFile": true,
  "fileCount": 2
}
```

详情额外多三个字段：

```json
{
  "content": "# 正文 …",              // SKILL.md 正文（已剥离 frontmatter）→ 编辑器改它
  "raw": "---\nname: ...\n---\n\n# 正文 …",   // SKILL.md 全文（含 frontmatter）→ 原文预览
  "frontmatter": { "name": "login-case-gen", "description": "..." }
}
```

## 3. 说明（description）怎么来的

1. 优先取 SKILL.md frontmatter 的 `description`；
2. 没有 frontmatter / 没有该字段 → 退化为**正文第一行有内容的文字**（跳过空行、Markdown 标题、列表符号）；
3. 都没有 → 空串（前端显示「（无说明）」）。

上限 200 字符，超出截断。

## 4. 新增规则

- 名称必填，作为目录名；已存在同名目录 → `Conflict`（409）。
- 生成的 SKILL.md = frontmatter（`name` + `description`）+ 用户填的正文。
- 正文为空时，正文用 `# <name>` 占位。
- 写文件失败 → 回滚刚建的目录，不留半个 Skill。

## 5. 保存（编辑）规则

- **目录名（= Skill 名称）不可改** —— 它是 Skill 的身份标识；保存只改文件内容。
- 请求体：`{description, content}`；`content` 是**正文**（不含 frontmatter）。
- 写回时：
  - frontmatter 里的**其它字段原样保留**（如 `allowed-tools`），只覆盖 `name` / `description`；
  - 没有 frontmatter 的老文件会被**补上** frontmatter（说明总得有个地方存）；
  - 正文为空时用 `# <name>` 占位（与新增一致）。
- 写回用 `write_bytes`（不经过 `write_text`），避免 Windows 上 `\n` 被转成 `\r\n`。
- 写回后 mtime 变了 → 列表里的「更新时间」随之更新。
- **幂等**：同样的说明 + 正文连续保存两次，文件内容完全一致（不会越存空行越多）。

## 6. 删除规则

- 整个 Skill 目录递归删除（`shutil.rmtree`），不要求目录为空。
- 目录不存在 → `NotFound`（404）。

## 7. 上传技能包（zip）规则

- 只接受 `.zip`；单包 ≤ 20MB。
- **技能根** = zip 内直接包含 `SKILL.md` 的目录；技能名 = 该目录名。
  - zip 根目录直接放 `SKILL.md` → 技能名取压缩包文件名（去扩展名）。
  - 一个包里有多个技能根 → 一次导入多个。
- 解压目标：`<workspace>/.aiqe/skills/<技能名>/`；重名 → `Conflict`。
- **zip-slip 防护**：成员名禁绝对路径、禁 `..`；解压后 `resolve()` 必须仍在目标目录内。
- **zip 炸弹防护**：解压总大小 ≤ 100MB，条目数 ≤ 2000。

## 8. 错误处理

全部抛 `BizException` 子类，由 `middleware/error_handler.py` 转成 `{ok:false, message}`：

| 场景 | 异常 | 提示文案 |
|------|------|----------|
| Skill 不存在 | `NotFound` | Skill「X」不存在 |
| 名称重复 | `Conflict` | Skill「X」已存在 |
| 名称不合法 | `BizException` | Skill 名称不合法：… |
| 名称为空 | `BizException` | 请输入 Skill 名称 |
| 项目没配工作空间 | `NotFound` | 项目未配置工作空间路径 |
| zip 无 SKILL.md | `BizException` | 压缩包中未找到 SKILL.md… |
| zip 路径非法 | `BizException` | 压缩包内含非法路径：… |
| 新增时索引写库失败 | `BizException` | Skill 写入数据库失败，已回滚工作空间目录：… |

## 9. 表结构的兜底

`models` / `agent_configs` 等表的 DDL 写在 `backend/init_db.sql` 里，
应用启动时会调 `app/db/ensure_schema.py` **补建缺失的表 / 补齐缺失的列**
（只执行 `CREATE TABLE IF NOT EXISTS` 和 `ALTER TABLE`，不动任何已有数据）。

> 不用 `python -m app.db.init_db` 来补表 —— 它会清空 `users` / `projects` 再重灌种子，
> 在共享库里跑会冲掉用户数据。

因此改完 DDL 后**重启后端即可生效**，不需要手动建表。
