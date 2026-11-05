<template>
  <div class="profile-page">
    <!-- 页头：与设置页同款（蓝条标题 + 右侧操作） -->
    <header class="profile-header">
      <div class="header-text">
        <h1>个人中心</h1>
        <p class="text-3">查看与维护个人资料、账号信息</p>
      </div>
      <div class="header-actions">
        <el-button :disabled="!dirty" @click="onReset">重置</el-button>
        <el-button type="primary" :icon="Check" :disabled="!dirty" @click="onSave">保存修改</el-button>
      </div>
    </header>

    <div class="profile-layout">
      <!-- 左：个人名片 -->
      <aside class="user-card">
        <div class="uc-top">
          <div class="avatar">{{ initial }}</div>
          <div class="uc-name-wrap">
            <div class="p-name">{{ form.name || '--' }}</div>
            <div class="p-username text-3 mono">@{{ form.username }}</div>
            <div class="p-role"><el-tag size="small" type="primary">{{ form.role }}</el-tag></div>
          </div>
        </div>
        <el-divider />
        <div class="uc-meta">
          <div class="meta-row">
            <span class="meta-key text-3">手机号</span>
            <span class="meta-val">{{ form.phone || '未绑定' }}</span>
          </div>
          <div class="meta-row">
            <span class="meta-key text-3">注册时间</span>
            <span class="meta-val">{{ form.createdAt || '--' }}</span>
          </div>
          <div class="meta-row">
            <span class="meta-key text-3">用户 ID</span>
            <span class="meta-val mono">{{ form.id || '--' }}</span>
          </div>
        </div>
      </aside>

      <!-- 右：设置卡片 -->
      <main class="profile-content">
        <!-- 基本信息 -->
        <section class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><User /></el-icon></span>
            <div>
              <h3>基本信息</h3>
              <p class="text-3">对外展示的个人资料</p>
            </div>
          </div>
          <div class="set-body">
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">姓名</span>
                <span class="row-desc text-3">显示在顶部导航与评论等位置</span>
              </div>
              <el-input v-model="form.name" class="row-control input-w" maxlength="20" placeholder="请输入姓名" />
            </div>
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">手机号</span>
                <span class="row-desc text-3">11 位手机号码</span>
              </div>
              <el-input v-model="form.phone" class="row-control input-w" maxlength="11" placeholder="请输入手机号" />
            </div>
          </div>
        </section>

        <!-- 账号信息（只读） -->
        <section class="set-card">
          <div class="set-card-head">
            <span class="set-icon"><el-icon><Lock /></el-icon></span>
            <div>
              <h3>账号信息</h3>
              <p class="text-3">由系统分配，不可修改</p>
            </div>
          </div>
          <div class="set-body">
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">登录账号</span>
                <span class="row-desc text-3">用于系统登录的唯一标识</span>
              </div>
              <span class="readonly-val mono">{{ form.username || '--' }}</span>
            </div>
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">角色</span>
                <span class="row-desc text-3">决定平台内的操作权限</span>
              </div>
              <el-tag type="primary" effect="plain">{{ form.role || '--' }}</el-tag>
            </div>
            <div class="set-row">
              <div class="row-text">
                <span class="row-label">注册时间</span>
                <span class="row-desc text-3">账号创建的时间</span>
              </div>
              <span class="readonly-val">{{ form.createdAt || '--' }}</span>
            </div>
          </div>
        </section>
      </main>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { Check, User, Lock } from '@element-plus/icons-vue'
import { useAuthStore } from '../../../stores/auth.js'
import { useUserStore } from '../../../stores/user.js'

const auth = useAuthStore()
const userStore = useUserStore()
const form = reactive({ id: '', name: '', phone: '', username: '', role: '', createdAt: '' })
const original = ref(null)

const initial = ref('U')
/** 有改动时才允许保存/重置 */
const dirty = computed(() => {
  if (!original.value) return false
  return form.name !== original.value.name || form.phone !== original.value.phone
})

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
/* 根元素同时挂载 tab-page-view（display:flex），显式改回块级避免子项收缩 */
.profile-page { display: block; width: 100%; padding: 0 0 32px; }

/* 页头：蓝条标题 + 右侧操作（与系统设置页一致） */
.profile-header {
  display: flex; align-items: center; justify-content: space-between;
  max-width: 1440px;
  margin: 0 auto 20px;
}
.header-text h1 {
  margin: 0 0 4px;
  font-size: 22px; font-weight: 700;
  color: var(--color-text);
  display: flex; align-items: center; gap: 10px;
}
.header-text h1::before {
  content: "";
  width: 4px; height: 20px;
  background: var(--color-primary);
  border-radius: 2px;
}
.header-text p { margin: 0; font-size: 13px; }
.header-actions { display: flex; gap: 0; }

/* 布局：左名片 + 右卡片 */
.profile-layout {
  display: flex; gap: 20px;
  align-items: flex-start;
  max-width: 1440px;
  margin: 0 auto;
}

/* 左侧个人名片 */
.user-card {
  width: 280px; flex-shrink: 0;
  position: sticky; top: 16px;
  padding: 24px 20px;
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.uc-top { display: flex; align-items: center; gap: 16px; }
.avatar {
  width: 64px; height: 64px; border-radius: 50%; flex-shrink: 0;
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
  color: #02131e; font-size: 26px; font-weight: 700;
  display: flex; align-items: center; justify-content: center;
  box-shadow: 0 0 16px var(--glow-primary);
}
.p-name { font-size: 17px; font-weight: 600; color: var(--color-text); }
.p-username { margin-top: 2px; font-size: 12.5px; }
.p-role { margin-top: 8px; }
.uc-meta .meta-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: 7px 0; font-size: 13px;
}
.meta-key { flex-shrink: 0; }
.meta-val { color: var(--color-text); text-align: right; }

/* 右侧卡片：与设置页 set-card 同款 */
.profile-content { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 16px; }
.set-card {
  background: var(--bg-surface);
  border: 1px solid var(--color-border);
  border-radius: 10px;
  overflow: hidden;
}
.set-card-head {
  display: flex; align-items: center; gap: 12px;
  padding: 14px 20px;
  border-bottom: 1px solid var(--color-border);
}
.set-card-head h3 { margin: 0; font-size: 14.5px; font-weight: 600; color: var(--color-text); }
.set-card-head p { margin: 2px 0 0; font-size: 12px; }
.set-icon {
  width: 32px; height: 32px; border-radius: 8px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  color: var(--color-primary);
  background: color-mix(in srgb, var(--color-primary) 12%, transparent);
  border: 1px solid color-mix(in srgb, var(--color-primary) 25%, transparent);
  font-size: 16px;
}
.set-body { padding: 6px 20px; }
.set-row {
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
  padding: 14px 0;
}
.set-row + .set-row { border-top: 1px dashed var(--color-border); }
.row-text { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.row-label { font-size: 13.5px; font-weight: 500; color: var(--color-text); }
.row-desc { font-size: 12px; }
.row-control.input-w { width: 320px; max-width: 45%; }
.readonly-val { color: var(--color-text-2); font-size: 13px; }
</style>
