-- AIQE 测试管理平台 - 数据库初始化脚本
-- 与 Part2 前端 mock 数据完全对齐（admin/123456 等）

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

-- 6 个测试用户（密码统一 123456，hash 由 app/db/init_db.py 启动时通过 bcrypt 生成）
-- 留空表，由 Python 脚本插入
