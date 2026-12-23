<template>
  <form class="auth-form" @submit.prevent="onSubmit">
    <h2>欢迎登录</h2>
    <p class="auth-subtitle mono">// Authentication Required</p>

    <div class="form-item">
      <label class="form-label required" for="username">账号</label>
      <el-input v-model="form.username" id="username" placeholder="请输入账号" maxlength="20" clearable />
    </div>

    <div class="form-item">
      <label class="form-label required" for="password">密码</label>
      <el-input v-model="form.password" id="password" type="password" placeholder="请输入密码" maxlength="30" show-password />
    </div>

    <div class="form-options">
      <el-checkbox v-model="form.remember">记住我</el-checkbox>
      <a class="text-primary" href="javascript:void(0)" @click="onForgot">忘记密码？</a>
    </div>

    <el-button class="submit-btn" type="primary" :loading="loading" native-type="submit" size="large">登 录</el-button>

    <div v-if="allowRegistration" class="auth-footer">
      还没有账号？<router-link to="/register" class="text-primary">立即注册</router-link>
    </div>


  </form>
</template>

<script setup>
const allowRegistration = import.meta.env.VITE_ALLOW_REGISTRATION === 'true'
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '../../../stores/auth.js'

const router = useRouter()
const project = useCurrentProjectStore()
const auth = useAuthStore()
const loading = ref(false)

const form = ref({ username: '', password: '', remember: false })

onMounted(() => {
  const remembered = localStorage.getItem('aiqe:remember-username')
  if (remembered) {
    form.value.username = remembered
    form.value.remember = true
  }
  if (auth.isLoggedIn) router.replace('/dashboard')
})

function onForgot() { ElMessage.info('请联系管理员重置密码（演示）') }

async function onSubmit() {
  if (loading.value) return
  loading.value = true
  const r = await auth.login({ username: form.value.username, password: form.value.password })
  if (!r.ok) { loading.value = false; ElMessage.error(r.message); return }
  if (form.value.remember) localStorage.setItem('aiqe:remember-username', form.value.username)
  else localStorage.removeItem('aiqe:remember-username')
  project.reset()
  await router.replace('/dashboard')
  loading.value = false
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
  letter-spacing: 0.5px;
  display: flex; align-items: center; gap: 8px;
}
.auth-form h2::before {
  content: '◇';
  color: var(--color-primary);
  font-size: 16px;
  text-shadow: 0 0 8px var(--glow-primary);
}
.auth-subtitle { color: var(--color-text-3); margin-bottom: 28px; font-size: 13px; letter-spacing: 0.3px; }
.form-item { margin-bottom: 18px; }
.form-label {
  display: block; margin-bottom: 6px;
  color: var(--color-text-2); font-size: 13px; font-weight: 500;
}
.form-label.required::before {
  content: '*'; color: var(--color-danger);
  margin-right: 4px;
  text-shadow: 0 0 8px var(--glow-danger);
}
.form-options {
  display: flex; align-items: center; justify-content: space-between;
  margin-bottom: 20px; font-size: 12px;
}
.form-options a:hover { text-shadow: 0 0 8px var(--glow-primary); }
.submit-btn { width: 100%; margin-top: 8px; letter-spacing: 1px; }
.auth-footer { margin-top: 18px; text-align: center; color: var(--color-text-3); font-size: 12px; }
.auth-footer a { font-weight: 500; }
.auth-footer a:hover { text-shadow: 0 0 8px var(--glow-primary); }
.auth-tip {
  margin-top: 20px; padding: 10px 14px;
  background: rgba(0, 212, 255, 0.05);
  border: 1px solid var(--color-border-glow);
  border-left: 3px solid var(--color-primary);
  border-radius: var(--radius);
  font-size: 12px; color: var(--color-text-2);
  font-family: var(--font-mono);
}
.auth-tip strong { color: var(--color-primary); }
</style>
