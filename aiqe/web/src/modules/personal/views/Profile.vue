<template>
  <div class="page-container">
    <div class="page-header">
      <h1>个人中心</h1>
    </div>

    <div class="glass-card page-form">
      <div class="profile-header">
        <div class="avatar">{{ initial }}</div>
        <div>
          <div class="p-name">{{ form.name || '--' }}</div>
          <div class="p-username text-3">@{{ form.username }}</div>
          <div class="p-role" style="margin-top: 8px;"><el-tag type="primary">{{ form.role }}</el-tag></div>
        </div>
      </div>

      <el-divider />

      <el-form :model="form" label-width="80px" label-position="top">
        <el-form-item label="姓名">
          <el-input v-model="form.name" maxlength="20" />
        </el-form-item>
        <el-form-item label="手机号">
          <el-input v-model="form.phone" maxlength="11" />
        </el-form-item>
        <el-form-item label="账号">
          <el-input v-model="form.username" disabled />
        </el-form-item>
        <el-form-item label="角色">
          <el-input v-model="form.role" disabled />
        </el-form-item>
        <el-form-item label="注册时间">
          <el-input v-model="form.createdAt" disabled />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="onSave">保存修改</el-button>
          <el-button @click="onReset">重置</el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../../../stores/auth.js'
import { useUserStore } from '../../../stores/user.js'

const auth = useAuthStore()
const userStore = useUserStore()
const form = reactive({ id: '', name: '', phone: '', username: '', role: '', createdAt: '' })
const original = ref(null)

const initial = ref('U')

function formatTime(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  const pad = n => n < 10 ? '0' + n : '' + n
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

onMounted(async () => {
  if (!auth.currentUser) return
  const full = await userStore.find(auth.currentUser.id) || auth.currentUser
  form.id = full.id
  form.name = full.name
  form.phone = full.phone || ''
  form.username = full.username
  form.role = full.role
  form.createdAt = formatTime(full.createdAt)
  initial.value = (full.name || full.username || 'U').slice(0, 1).toUpperCase()
  original.value = { ...form }
})

function onReset() {
  if (original.value) Object.assign(form, original.value)
}

async function onSave() {
  const r = await userStore.update(form.id, { name: form.name, phone: form.phone })
  if (!r.ok) { ElMessage.error(r.message); return }
  // 同步当前会话
  auth.updateLocalUser({ name: r.user.name, phone: r.user.phone })
  ElMessage.success('保存成功')
  original.value = { ...form }
  initial.value = (r.user.name || r.user.username).slice(0, 1).toUpperCase()
}
</script>

<style scoped>
.profile-header {
  display: flex; align-items: center; gap: 20px;
  padding-bottom: 8px;
}
.avatar {
  width: 72px; height: 72px; border-radius: 50%;
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
  color: #02131e; font-size: 28px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 0 16px var(--glow-primary);
}
.p-name { font-size: 18px; font-weight: 600; }
.p-username { margin-top: 2px; }
</style>
