<template>
  <div class="page-container">
    <div class="page-header">
      <h1>菜单示例 / 列表</h1>
      <div class="desc">本页面演示：1) 二级菜单的展示 &nbsp; 2) 跨页面跳转 &nbsp; 3) 子页面中触发新 Tab</div>
    </div>

    <div class="glass-card">
      <div class="glass-card-title">示例数据列表（卡片视图）</div>
      <el-row :gutter="16">
        <el-col v-for="item in items" :key="item.id" :span="8" style="margin-bottom: 16px;">
          <div class="item-card" :style="{ '--item-color': item.color }" @click="openDetail(item)">
            <div class="ic-header">
              <span class="ic-bar"></span>
              <span class="ic-title">{{ item.title }}</span>
            </div>
            <div class="ic-desc">{{ item.desc }}</div>
            <div class="ic-count">// count: <strong>{{ item.count }}</strong></div>
          </div>
        </el-col>
      </el-row>
    </div>

    <div class="glass-card" style="margin-top: 16px;">
      <div class="glass-card-title">跨页面跳转演示</div>
      <p class="text-3" style="font-size: 13px; margin-bottom: 16px;">点击下方按钮体验不同跳转方式：</p>
      <el-space wrap>
        <el-button type="primary" @click="openMenu('MenuExampleDetail', '菜单示例 - 详情', '/menu-example/detail')">在新 Tab 中打开详情页</el-button>
        <el-button @click="openMenu('Settings', '系统设置', '/system/settings')">打开系统设置</el-button>
        <el-button @click="openMenu('Profile', '个人中心', '/profile')">打开个人中心</el-button>
        <el-button @click="openMenu('SystemUserList', '用户管理', '/system/user/list')">打开用户管理</el-button>
        <el-button type="danger" @click="closeSelf">关闭当前 Tab</el-button>
      </el-space>
    </div>
  </div>
</template>

<script setup>
import { useRouter, useRoute } from 'vue-router'
import { useTabsStore } from '../../../stores/tabs.js'
import { ElMessage } from 'element-plus'

const router = useRouter()
const route = useRoute()
const tabs = useTabsStore()

const items = [
  { id: 1, title: '接口自动化测试', desc: '演示基于录制生成接口测试用例', count: 32, color: '#00d4ff' },
  { id: 2, title: 'UI 自动化测试',   desc: '演示基于录制的 UI 自动化脚本',   count: 18, color: '#10b981' },
  { id: 3, title: '性能测试',         desc: '演示压测场景与报告',             count: 6,  color: '#fbbf24' },
  { id: 4, title: '测试点管理',       desc: '统一管理功能测试点',             count: 45, color: '#a855f7' },
  { id: 5, title: '测试计划编排',     desc: '可视化的测试计划编排',           count: 12, color: '#06b6d4' },
  { id: 6, title: '测试报告',         desc: '自动生成测试报告',               count: 27, color: '#ec4899' }
]

function openDetail(item) {
  router.push({ name: 'MenuExampleDetail', query: { id: item.id } }).catch(() => {})
}

function openMenu(name, title, path) {
  // 用 path 推断 id
  const id = name === 'MenuExampleDetail' ? 'menu-example-detail'
           : name === 'Settings' ? 'system-settings'
           : name === 'Profile' ? 'profile'
           : name === 'SystemUserList' ? 'system-user'
           : name
  tabs.open({ id, name, title, path, query: {} })
  router.push({ path, query: {} }).catch(() => {})
}

function closeSelf() {
  const id = 'menu-example-list'
  tabs.close(id)
}
</script>

<style scoped>
.item-card {
  cursor: pointer; padding: 16px;
  background: var(--bg-surface); border: 1px solid var(--color-border);
  border-radius: var(--radius); backdrop-filter: blur(12px);
  transition: var(--transition); position: relative; overflow: hidden;
}
.item-card::before {
  content: ''; position: absolute; top: 0; left: 0; right: 0; height: 1px;
  background: linear-gradient(90deg, transparent, var(--item-color), transparent);
  opacity: 0.5;
}
.item-card:hover {
  border-color: var(--item-color);
  transform: translateY(-2px);
  box-shadow: 0 8px 24px rgba(0,0,0,0.3), 0 0 20px var(--item-color);
}
.ic-header { display: flex; align-items: center; gap: 8px; margin-bottom: 8px; }
.ic-bar { width: 4px; height: 22px; border-radius: 2px; background: var(--item-color); box-shadow: 0 0 8px var(--item-color); }
.ic-title { font-weight: 600; }
.ic-desc { color: var(--color-text-3); font-size: 12px; line-height: 1.6; }
.ic-count { font-size: 12px; color: var(--color-text-3); margin-top: 8px; font-family: var(--font-mono); }
.ic-count strong { color: var(--item-color); margin-left: 4px; }
</style>
