-- AIQE 测试管理平台 - 数据库初始化脚本

CREATE DATABASE IF NOT EXISTS aiqe_project
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE aiqe_project;

-- 用户表
CREATE TABLE IF NOT EXISTS users (
  id            VARCHAR(32)  PRIMARY KEY,
  username      VARCHAR(20)  NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  name          VARCHAR(20)  NOT NULL,
  phone         VARCHAR(11)  DEFAULT '',
  role          VARCHAR(20)  NOT NULL DEFAULT '普通用户',
  status        VARCHAR(10)  NOT NULL DEFAULT 'enabled',
  created_at    BIGINT       NOT NULL,
  KEY idx_users_role   (role),
  KEY idx_users_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 项目表
CREATE TABLE IF NOT EXISTS projects (
  id              VARCHAR(32)   PRIMARY KEY,
  name            VARCHAR(100)  NOT NULL,
  description     TEXT,
  workspace_path  VARCHAR(500),
  is_active       TINYINT(1)    NOT NULL DEFAULT 1,
  is_default      TINYINT(1)    NOT NULL DEFAULT 0,
  is_deleted      TINYINT(1)    NOT NULL DEFAULT 0,
  created_at      BIGINT        NOT NULL,
  updated_at      BIGINT        NOT NULL,
  UNIQUE KEY uk_name_active (name, is_deleted),
  KEY idx_projects_active (is_active, is_deleted)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_members (
  project_id VARCHAR(32) NOT NULL,
  user_id VARCHAR(32) NOT NULL,
  role VARCHAR(20) NOT NULL,
  PRIMARY KEY (project_id,user_id),
  KEY ix_members_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_preferences (
  user_id VARCHAR(32) PRIMARY KEY,
  project_id VARCHAR(32) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS project_documents (
  project_id VARCHAR(32) NOT NULL,
  kind VARCHAR(24) NOT NULL,
  doc_id VARCHAR(64) NOT NULL,
  payload MEDIUMTEXT NOT NULL,
  updated_at BIGINT NOT NULL,
  PRIMARY KEY(project_id,kind,doc_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS studio_runs (
  id CHAR(32) NOT NULL PRIMARY KEY,
  project_id VARCHAR(32) NOT NULL,
  runner VARCHAR(64) NOT NULL,
  state VARCHAR(16) NOT NULL,
  created_at BIGINT NOT NULL,
  updated_at BIGINT NOT NULL,
  lease VARCHAR(32) NOT NULL DEFAULT '',
  request_key VARCHAR(100) DEFAULT NULL,
  summary TEXT NOT NULL,
  snapshot MEDIUMTEXT NOT NULL,
  result MEDIUMTEXT NOT NULL,
  UNIQUE KEY dedupe (project_id, request_key),
  KEY history (project_id, created_at),
  KEY queue (project_id, runner, state, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS studio_events (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  project_id VARCHAR(32) NOT NULL,
  actor VARCHAR(100) NOT NULL,
  action VARCHAR(60) NOT NULL,
  detail VARCHAR(255) NOT NULL,
  created_at BIGINT NOT NULL,
  KEY timeline (project_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS workspace_versions (
  id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  project_id VARCHAR(32) NOT NULL,
  asset_path VARCHAR(500) NOT NULL,
  digest CHAR(64) NOT NULL,
  content MEDIUMTEXT,
  author VARCHAR(80) NOT NULL,
  event_type VARCHAR(20) NOT NULL,
  created_at BIGINT NOT NULL,
  KEY ix_workspace_history(project_id,asset_path,id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 会话表：AI 对话的会话状态（AgentScope AgentState 的 JSON）
CREATE TABLE IF NOT EXISTS chat_sessions (
  id            VARCHAR(32)  NOT NULL,
  user_id       VARCHAR(32)  NOT NULL,
  project_id    VARCHAR(32)  NOT NULL DEFAULT '',
  title         VARCHAR(200) NOT NULL DEFAULT '',
  state_json    LONGTEXT     NOT NULL,
  message_count INT          NOT NULL DEFAULT 0,
  created_at    BIGINT       NOT NULL,
  updated_at    BIGINT       NOT NULL,
  PRIMARY KEY (id, user_id),
  KEY idx_chat_sessions_user (user_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 模型配置表：模型中心（接口类型 / 模型代码 / base_url / 密钥 / 是否默认）
CREATE TABLE IF NOT EXISTS models (
  id          VARCHAR(32)   PRIMARY KEY,
  name        VARCHAR(100)  NOT NULL,
  provider    VARCHAR(50)   NOT NULL,
  model_code  VARCHAR(100)  NOT NULL,
  base_url    VARCHAR(500)  NOT NULL DEFAULT '',
  api_key     VARCHAR(500)  NOT NULL DEFAULT '',
  is_default  TINYINT(1)    NOT NULL DEFAULT 0,
  created_at  BIGINT        NOT NULL,
  updated_at  BIGINT        NOT NULL,
  UNIQUE KEY uk_models_name (name),
  KEY idx_models_provider (provider),
  KEY idx_models_default (is_default)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 提示词表：提示词中心（平台常用的系统提示词）
CREATE TABLE IF NOT EXISTS prompts (
  id          VARCHAR(32)   PRIMARY KEY,
  name        VARCHAR(100)  NOT NULL,
  content     LONGTEXT      NOT NULL,
  category    VARCHAR(50)   NOT NULL DEFAULT '',
  created_at  BIGINT        NOT NULL,
  updated_at  BIGINT        NOT NULL,
  UNIQUE KEY uk_prompts_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 智能体配置表：智能体中心
-- 配置本身存 DB；每个智能体在项目工作空间下还有一个独立目录
--   <project.workspace_path>/.aiqe/agents/agent_<时间戳>/
--
-- 字段说明（与「选择 skills / mcp 后回写」的数据格式对齐）：
--   skills            LONGTEXT —— 绑定的 Skill 名称列表，JSON 数组字符串
--                              例：'["aiqe-pc-testpoint", "aiqe-pc-case-generator"]'
--   mcp_clients      LONGTEXT —— 绑定的 MCP 名称列表，JSON 数组字符串，例：'[]'
--   model_id          VARCHAR —— 绑定的模型 id（来自模型中心），空串 = 不绑定
--   workspace_path    VARCHAR —— 智能体工作空间路径（相对项目工作空间）
--   migration_pending TINYINT —— 是否待迁移到新的执行引擎，0 = 不需要
--   engine_code       VARCHAR —— 目标执行引擎代码（AgentScope / ClaudeCode …）
CREATE TABLE IF NOT EXISTS agent_configs (
  id                VARCHAR(32)   PRIMARY KEY,
  name              VARCHAR(100)  NOT NULL,
  description       VARCHAR(500)  NOT NULL DEFAULT '',
  system_prompt     LONGTEXT      NOT NULL,
  model_id          VARCHAR(100)  NOT NULL DEFAULT '',
  skills            LONGTEXT      NOT NULL,
  mcp_clients       LONGTEXT      NOT NULL,
  prompts          LONGTEXT      NOT NULL,
  workspace_path    VARCHAR(500)  NOT NULL DEFAULT '',
  project_id        VARCHAR(32)   NOT NULL,
  migration_pending TINYINT(1)    NOT NULL DEFAULT 0,
  enabled           TINYINT(1)    NOT NULL DEFAULT 1,
  engine_code       VARCHAR(50)   NOT NULL DEFAULT 'AgentScope',
  created_at        BIGINT        NOT NULL,
  updated_at        BIGINT        NOT NULL,
  UNIQUE KEY uk_agent_configs_name (project_id, name),
  KEY idx_agent_configs_project (project_id, updated_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 智能体会话表：一次对话的上下文说明
-- 对话上下文（AgentState）本身存在 chat_sessions 里，这里补上「属于谁、
-- 关联哪个智能体、在哪个目录跑的、是什么类型的会话」，让历史列表能按
-- 项目 / 智能体 / 时间过滤，也能把会话恢复回原来的工作空间。
--
--   acp_session_id  AgentScope 会话 id（= chat_sessions.id，对话上下文按它存取）
--   cwd             会话工作空间：选了智能体 = 它自己的目录；没选 = 项目目录
--   status          running（进行中）/ stopped（已停止）
CREATE TABLE IF NOT EXISTS agent_sessions (
  id              VARCHAR(32)   PRIMARY KEY,
  user_id         VARCHAR(32)   NOT NULL,
  project_id      VARCHAR(32)   NOT NULL DEFAULT '',
  agent_id        VARCHAR(32)   NOT NULL DEFAULT '',
  session_type    VARCHAR(50)   NOT NULL DEFAULT '',
  title           VARCHAR(200)  NOT NULL DEFAULT '新会话',
  acp_session_id  VARCHAR(64)   NOT NULL,
  cwd             VARCHAR(500)  NOT NULL DEFAULT '',
  status          VARCHAR(20)   NOT NULL DEFAULT 'running',
  stop_reason     VARCHAR(200)  NOT NULL DEFAULT '',
  cancelled_at    BIGINT        NULL DEFAULT NULL,
  created_at      BIGINT        NOT NULL,
  updated_at      BIGINT        NOT NULL,
  KEY idx_agent_sessions_user (user_id, created_at),
  KEY idx_agent_sessions_project (project_id, created_at),
  KEY idx_agent_sessions_agent (agent_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 6 个测试用户（密码统一 123456，hash 由 app/db/init_db.py 启动时通过 bcrypt 生成）
-- 留空表，由 Python 脚本插入

-- 后台采集任务表（子 agent 式的长任务：主对话只关心状态）
CREATE TABLE IF NOT EXISTS collect_tasks (
  id              VARCHAR(64)  PRIMARY KEY,
  project_id      VARCHAR(64)  NOT NULL,
  user_id         VARCHAR(32)  NOT NULL DEFAULT '',
  agent_id        VARCHAR(64)  NOT NULL DEFAULT '',
  session_id      VARCHAR(64)  NOT NULL DEFAULT '',
  task_type       VARCHAR(32)  NOT NULL DEFAULT 'web_collect',
  base_url        VARCHAR(512) NOT NULL DEFAULT '',
  module_name     VARCHAR(128) NOT NULL DEFAULT '',
  urls_json       TEXT         NOT NULL,
  status          VARCHAR(32)  NOT NULL DEFAULT 'queued',
  progress        INT          NOT NULL DEFAULT 0,
  total           INT          NOT NULL DEFAULT 0,
  message         VARCHAR(500) NOT NULL DEFAULT '',
  result_json     TEXT         NOT NULL,
  output_dir      VARCHAR(500) NOT NULL DEFAULT '',
  artifact_prefix VARCHAR(500) NOT NULL DEFAULT '',
  created_at      BIGINT       NOT NULL,
  updated_at      BIGINT       NOT NULL,
  KEY idx_collect_tasks_project (project_id, status),
  KEY idx_collect_tasks_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- 产物中心：工作空间里的文件上传到对象存储后的索引
CREATE TABLE IF NOT EXISTS artifact_records (
  id           VARCHAR(64)  PRIMARY KEY,
  project_id   VARCHAR(64)  NOT NULL,
  object_name  VARCHAR(500) NOT NULL,
  local_path   VARCHAR(500) NOT NULL DEFAULT '',
  size         BIGINT       NOT NULL DEFAULT 0,
  content_type VARCHAR(120) NOT NULL DEFAULT '',
  created_at   BIGINT       NOT NULL,
  KEY idx_artifact_project (project_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
