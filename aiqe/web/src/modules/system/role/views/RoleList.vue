<template>
  <div class="page-container">
    <div class="page-header">
      <h1>系统管理 / 角色管理</h1>
      <div class="desc">演示用：展示已注册到系统的角色清单（仅查看，不开放编辑）</div>
    </div>

    <el-row :gutter="16">
      <el-col v-for="r in userStore.roles" :key="r.value" :span="6" style="margin-bottom: 16px;">
        <div class="role-card" :style="{ '--rc-color': colorOf(r.value), '--rc-glow': colorOf(r.value) + '40' }">
          <div class="rc-icon">{{ r.value.slice(0, 1) }}</div>
          <div class="rc-name">{{ r.label }}</div>
          <div class="rc-desc">系统内置角色</div>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { useUserStore } from '../../../../stores/user.js'

const userStore = useUserStore()

const colorMap = {
  '超级管理员': '#f43f5e',
  '测试工程师': '#00d4ff',
  '开发工程师': '#10b981',
  '普通用户':   '#a855f7',
  '只读用户':   '#64748b'
}
function colorOf(v) { return colorMap[v] || '#00d4ff' }
</script>

<style scoped>
.role-card {
  padding: 24px 20px; text-align: center;
  background: var(--bg-surface); border: 1px solid var(--color-border);
  border-radius: var(--radius); backdrop-filter: blur(12px);
  transition: var(--transition);
  position: relative; overflow: hidden;
}
.role-card::before {
  content: ''; position: absolute; top: 0; left: 0; right: 0; height: 1px;
  background: linear-gradient(90deg, transparent, var(--rc-color), transparent);
}
.role-card:hover { transform: translateY(-2px); border-color: var(--rc-color); box-shadow: 0 8px 24px rgba(0,0,0,0.3), 0 0 20px var(--rc-glow); }
.role-card .rc-icon {
  width: 56px; height: 56px; margin: 0 auto 12px;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--rc-color), color-mix(in srgb, var(--rc-color) 50%, transparent));
  color: #fff; font-size: 22px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 0 16px var(--rc-glow);
}
.role-card .rc-name { font-size: 15px; font-weight: 600; margin-bottom: 4px; }
.role-card .rc-desc { font-size: 12px; color: var(--color-text-3); }
</style>
