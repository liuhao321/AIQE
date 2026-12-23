<template>
  <div class="page-container">
    <div class="page-header">
      <h1>菜单示例 / 详情 / {{ item.title }}</h1>
      <div class="desc">本页面演示：接收 URL 参数渲染不同内容</div>
    </div>

    <div class="glass-card" style="max-width: 720px;">
      <div class="glass-card-title">基础信息</div>
      <el-descriptions :column="1" border>
        <el-descriptions-item label="ID">{{ item.id }}</el-descriptions-item>
        <el-descriptions-item label="名称">{{ item.title }}</el-descriptions-item>
        <el-descriptions-item label="描述">{{ item.desc }}</el-descriptions-item>
        <el-descriptions-item label="关联用例数">{{ item.count }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatTime(item.createdAt) }}</el-descriptions-item>
      </el-descriptions>
    </div>

    <div class="glass-card" style="margin-top: 16px; max-width: 720px;">
      <div class="glass-card-title">操作</div>
      <el-space wrap>
        <el-button @click="goBack">← 返回列表</el-button>
        <el-button @click="openMenu('Settings', '系统设置', '/system/settings')">跳转系统设置</el-button>
        <el-button type="danger" @click="closeSelf">关闭当前 Tab</el-button>
      </el-space>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useTabsStore } from '../../../stores/tabs.js'

const route = useRoute()
const router = useRouter()
const tabs = useTabsStore()

const data = {
  '1': { id: 1, title: '接口自动化测试', desc: '演示基于录制生成接口测试用例', count: 32, createdAt: Date.now() - 86400000 * 5 },
  '2': { id: 2, title: 'UI 自动化测试',   desc: '演示基于录制的 UI 自动化脚本',   count: 18, createdAt: Date.now() - 86400000 * 8 },
  '3': { id: 3, title: '性能测试',         desc: '演示压测场景与报告',             count: 6,  createdAt: Date.now() - 86400000 * 12 },
  '4': { id: 4, title: '测试点管理',       desc: '统一管理功能测试点',             count: 45, createdAt: Date.now() - 86400000 * 15 },
  '5': { id: 5, title: '测试计划编排',     desc: '可视化的测试计划编排',           count: 12, createdAt: Date.now() - 86400000 * 20 },
  '6': { id: 6, title: '测试报告',         desc: '自动生成测试报告',               count: 27, createdAt: Date.now() - 86400000 * 25 }
}

const item = computed(() => data[route.query.id] || data['1'])

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const pad = n => n < 10 ? '0' + n : '' + n
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function goBack() {
  tabs.open({ id: 'menu-example-list', name: 'MenuExampleList', title: '列表页', path: '/menu-example/list' })
  router.push('/menu-example/list')
  setTimeout(() => tabs.close('menu-example-detail'), 50)
}

function openMenu(name, title, path) {
  const id = name === 'Settings' ? 'system-settings' : name
  tabs.open({ id, name, title, path, query: {} })
  router.push(path)
}

function closeSelf() {
  tabs.close('menu-example-detail')
}
</script>
