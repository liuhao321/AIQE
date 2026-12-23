<template>
  <div class="page-container">
    <div class="page-header">
      <h1>{{ isEdit ? '编辑用户' : '新增用户' }}</h1>
    </div>

    <div class="glass-card page-form page-form--narrow">
      <el-form :model="form" :rules="rules" ref="formRef" label-width="80px" label-position="top">
        <el-form-item label="账号" prop="username">
          <el-input v-model="form.username" :disabled="isEdit" maxlength="20" placeholder="3-20 位字母/数字/下划线" />
          <div class="form-tip">{{ isEdit ? '编辑时账号不可修改' : '登录所用账号，注册后不可修改' }}</div>
        </el-form-item>

        <el-form-item label="姓名" prop="name">
          <el-input v-model="form.name" maxlength="20" placeholder="请输入真实姓名" />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input v-model="form.password" maxlength="30" :placeholder="isEdit ? '留空则不修改' : '至少 6 位'" />
          <div class="form-tip">新增时必填；编辑时如留空则不修改</div>
        </el-form-item>

        <el-form-item label="手机号" prop="phone">
          <el-input v-model="form.phone" maxlength="11" placeholder="11 位手机号（选填）" />
        </el-form-item>

        <el-form-item label="角色" prop="role">
          <el-select v-model="form.role" placeholder="请选择角色" style="width: 100%;">
            <el-option v-for="r in userStore.roles" :key="r.value" :label="r.label" :value="r.value" />
          </el-select>
        </el-form-item>

        <el-form-item label="状态" prop="status">
          <el-radio-group v-model="form.status">
            <el-radio value="enabled">启用</el-radio>
            <el-radio value="disabled">禁用</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="loading" @click="onSubmit">保存</el-button>
          <el-button @click="onCancel">取消</el-button>
        </el-form-item>
      </el-form>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useUserStore } from '../../../../stores/user.js'
import { useTabsStore } from '../../../../stores/tabs.js'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const tabs = useTabsStore()

const formRef = ref(null)
const loading = ref(false)
const isEdit = computed(() => !!route.query.id)

const form = reactive({
  username: '', name: '', password: '', phone: '', role: '', status: 'enabled'
})

const rules = {
  username: [
    { required: true, message: '请输入账号', trigger: 'blur' },
    { pattern: /^[a-zA-Z0-9_]{3,20}$/, message: '账号为 3-20 位字母/数字/下划线', trigger: 'blur' }
  ],
  name: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  password: [{
    validator: (rule, value, cb) => {
      if (isEdit.value && !value) return cb()
      if (!value || value.length < 6) return cb(new Error('密码长度至少 6 位'))
      cb()
    }, trigger: 'blur'
  }],
  phone: [{
    validator: (rule, value, cb) => {
      if (!value) return cb()
      if (!/^1[3-9]\d{9}$/.test(value)) return cb(new Error('手机号格式不正确'))
      cb()
    }, trigger: 'blur'
  }],
  role: [{ required: true, message: '请选择角色', trigger: 'change' }]
}

onMounted(async () => {
  if (isEdit.value) {
    const u = await userStore.find(route.query.id)
    if (!u) { ElMessage.error('用户不存在'); setTimeout(() => onCancel(), 600); return }
    form.username = u.username
    form.name = u.name
    form.phone = u.phone || ''
    form.role = u.role
    form.status = u.status
  }
})

async function onSubmit() {
  try {
    await formRef.value.validate()
  } catch { return }
  loading.value = true
  const data = { ...form }
  if (isEdit.value && !data.password) delete data.password
  const r = isEdit.value
    ? await userStore.update(route.query.id, data)
    : await userStore.add(data)
  loading.value = false
  if (!r.ok) { ElMessage.error(r.message); return }
  ElMessage.success(isEdit.value ? '已保存修改' : '已创建用户')
  setTimeout(() => onCancel(), 500)
}

function onCancel() {
  // 关闭当前 tab
  const tabId = isEdit.value ? `user-form-${route.query.id}` : 'user-form-new'
  tabs.close(tabId)
  // 切回列表
  router.push('/system/user/list')
}
</script>

<style scoped>
.form-tip { color: var(--color-text-3); font-size: 12px; margin-top: 4px; }
</style>
