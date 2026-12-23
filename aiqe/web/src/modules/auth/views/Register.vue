<template>
  <form class="auth-form" @submit.prevent="onSubmit">
    <h2>创建账号</h2>
    <p class="auth-subtitle mono">// Create New Account</p>

    <div class="form-item">
      <label class="form-label required" for="r-username">账号</label>
      <el-input v-model="form.username" id="r-username" placeholder="3-20 位字母/数字/下划线" maxlength="20" clearable />
    </div>

    <div class="form-item">
      <label class="form-label required" for="r-name">姓名</label>
      <el-input v-model="form.name" id="r-name" placeholder="请输入真实姓名" maxlength="20" clearable />
    </div>

    <div class="form-item">
      <label class="form-label required" for="r-password">密码</label>
      <el-input v-model="form.password" id="r-password" type="password" placeholder="至少 6 位" maxlength="30" show-password />
    </div>

    <div class="form-item">
      <label class="form-label required" for="r-confirm">确认密码</label>
      <el-input v-model="form.confirm" id="r-confirm" type="password" placeholder="请再次输入密码" maxlength="30" show-password />
    </div>

    <div class="form-item">
      <label class="form-label" for="r-phone">手机号（选填）</label>
      <el-input v-model="form.phone" id="r-phone" placeholder="11 位手机号" maxlength="11" clearable />
    </div>

    <el-button class="submit-btn" type="primary" native-type="submit" size="large" :loading="loading">注 册</el-button>

    <div class="auth-footer">
      已有账号？<router-link to="/login" class="text-primary">前往登录</router-link>
    </div>
  </form>
</template>

<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../../../stores/auth.js'

const router = useRouter()
const auth = useAuthStore()
const loading = ref(false)

const form = ref({ username: '', name: '', password: '', confirm: '', phone: '' })

async function onSubmit() {
  const r = await auth.register({ ...form.value })
  if (!r.ok) { ElMessage.error(r.message); return }
  loading.value = true
  ElMessage.success('注册成功，请登录')
  setTimeout(() => router.replace('/login'), 600)
}
</script>

<style scoped>
.auth-form {
  width: 100%; max-width: 400px;
  background: rgba(15, 23, 42, 0.6);
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  padding: 36px 32px;
  box-shadow: var(--shadow-lg), 0 0 32px rgba(0, 212, 255, 0.1);
  position: relative;
  overflow: hidden;
}
.auth-form::before {
  content: '';
  position: absolute; top: 0; left: 0; right: 0; height: 1px;
  background: linear-gradient(90deg, transparent, var(--color-primary), var(--color-secondary), transparent);
}
.auth-form h2 {
  font-size: 26px; font-weight: 700; margin-bottom: 6px;
  background: linear-gradient(135deg, #fff, var(--color-primary));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  display: flex; align-items: center; gap: 8px;
}
.auth-form h2::before {
  content: '◇'; color: var(--color-primary); font-size: 16px;
  text-shadow: 0 0 8px var(--glow-primary);
}
.auth-subtitle { color: var(--color-text-3); margin-bottom: 28px; font-size: 13px; letter-spacing: 0.3px; }
.form-item { margin-bottom: 16px; }
.form-label {
  display: block; margin-bottom: 6px;
  color: var(--color-text-2); font-size: 13px; font-weight: 500;
}
.form-label.required::before {
  content: '*'; color: var(--color-danger);
  margin-right: 4px; text-shadow: 0 0 8px var(--glow-danger);
}
.submit-btn { width: 100%; margin-top: 8px; letter-spacing: 1px; }
.auth-footer { margin-top: 18px; text-align: center; color: var(--color-text-3); font-size: 12px; }
.auth-footer a { font-weight: 500; }
.auth-footer a:hover { text-shadow: 0 0 8px var(--glow-primary); }
</style>
