<template>
  <div class="page-container">
    <div class="page-header">
      <h1>系统设置</h1>
    </div>

    <div class="glass-card page-form">
      <div class="glass-card-title">基础配置</div>
      <el-form :model="form" label-width="100px" label-position="left">
        <el-form-item label="平台名称">
          <el-input v-model="form.siteName" />
        </el-form-item>
        <el-form-item label="默认主题">
          <el-select v-model="form.theme" style="width: 100%;">
            <el-option label="浅色（蓝白 - 规划中）" value="light" disabled />
            <el-option label="深色（蓝白科技）" value="dark" />
          </el-select>
        </el-form-item>
        <el-form-item label="每页条数">
          <el-select v-model="form.pageSize" style="width: 100%;">
            <el-option v-for="n in [10, 20, 50, 100]" :key="n" :label="n + ' 条/页'" :value="String(n)" />
          </el-select>
        </el-form-item>
        <el-form-item label="系统通知">
          <el-checkbox v-model="form.notify">开启新消息提醒</el-checkbox>
          <div style="margin-top: 6px;"><el-checkbox v-model="form.email" disabled>开启邮件通知（规划中）</el-checkbox></div>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSave">保存</el-button>
          <el-button type="danger" @click="onResetData">清空所有演示数据</el-button>
        </el-form-item>
      </el-form>
    </div>

    <div class="glass-card page-form" style="margin-top: 16px;">
      <div class="glass-card-title">关于</div>
      <p class="text-2" style="line-height: 1.8; font-size: 13px;">
        <strong>版本：</strong>v2.0.0-demo<br />
        <strong>技术栈：</strong>Vue 3 + Vite + Element Plus + Pinia + Vue Router<br />
        <strong>数据存储：</strong>浏览器 localStorage<br />
        <strong>目录：</strong>模块化分层，业务模块自包含，扩展新功能不改旧代码
      </p>
    </div>
  </div>
</template>

<script setup>
import { reactive, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '../../../../stores/auth.js'
import { useTabsStore } from '../../../../stores/tabs.js'
import { storage } from '../../../../utils/storage.js'

const router = useRouter()
const auth = useAuthStore()
const tabs = useTabsStore()

const form = reactive({ siteName: 'AIQE 测试管理平台', theme: 'dark', pageSize: '10', notify: true, email: false })

onMounted(() => {
  const saved = storage.get('site-settings', null)
  if (saved) Object.assign(form, saved)
})

function onSave() {
  storage.set('site-settings', { ...form })
  ElMessage.success('设置已保存（本地）')
}

function onResetData() {
  ElMessageBox.confirm('此操作会清空所有 localStorage 演示数据（包括用户、当前会话等），确定继续？', '清空所有数据', {
    confirmButtonText: '清空', cancelButtonText: '取消', type: 'warning'
  }).then(() => {
    Object.keys(localStorage).filter(k => k.startsWith('aiqe:')).forEach(k => localStorage.removeItem(k))
    auth.logout()
    tabs.closeAll()
    ElMessage.success('已清空，3 秒后跳转到登录页')
    setTimeout(() => router.push('/login'), 3000)
  }).catch(() => {})
}
</script>
