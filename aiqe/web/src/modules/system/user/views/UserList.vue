<template>
  <div class="page-container">
    <!-- 操作栏：标题 + 数量 + 弱化提示（左） / 新增按钮（右），底部细分割线 -->
    <div class="page-action-bar">
      <div class="page-title-area">
        <h1 class="page-title">
          用户管理
          <span class="count">共 {{ total }} 个用户</span>
        </h1>
        <div class="action-hint">
          <el-icon><InfoFilled /></el-icon>
          系统用户的增删改查，新增/编辑后自动持久化
        </div>
      </div>
      <el-button type="primary" :icon="Plus" @click="openForm()">新增用户</el-button>
    </div>

    <div class="glass-card" style="padding: 0;">
      <!-- 工具栏：搜索筛选 -->
      <div class="toolbar">
        <div class="toolbar-left">
          <el-input v-model="filter.keyword" placeholder="搜索 账号/姓名/手机号" clearable style="width: 240px;" @keyup.enter="onSearch" />
          <el-select v-model="filter.role" placeholder="全部角色" clearable style="width: 140px;">
            <el-option v-for="r in userStore.roles" :key="r.value" :label="r.label" :value="r.value" />
          </el-select>
          <el-select v-model="filter.status" placeholder="全部状态" clearable style="width: 120px;">
            <el-option label="启用" value="enabled" />
            <el-option label="禁用" value="disabled" />
          </el-select>
          <el-button type="primary" @click="onSearch" plain>🔍 搜索</el-button>
          <el-button @click="onReset">重置</el-button>
        </div>
      </div>

      <!-- 表格 -->
      <el-table :data="rows" stripe>
        <el-table-column prop="id" label="ID" width="100" />
        <el-table-column prop="username" label="账号" width="120">
          <template #default="{ row }"><strong>{{ row.username }}</strong></template>
        </el-table-column>
        <el-table-column prop="name" label="姓名" width="120" />
        <el-table-column prop="phone" label="手机号" min-width="140" />
        <el-table-column prop="role" label="角色" width="120" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag v-if="row.status === 'enabled'" type="success">启用</el-tag>
            <el-tag v-else type="info">禁用</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="170">
          <template #default="{ row }">
            <span class="text-3 mono">{{ formatTime(row.createdAt) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <div class="row-actions">
              <el-button size="small" @click="openForm(row.id)">编辑</el-button>
              <el-button size="small" @click="openResetPwd(row)">重置密码</el-button>
              <el-button v-if="row.username !== 'admin'" size="small" @click="onToggle(row)">
                {{ row.status === 'enabled' ? '禁用' : '启用' }}
              </el-button>
              <el-button v-if="row.username !== 'admin'" size="small" type="danger" @click="onDelete(row)">删除</el-button>
            </div>
          </template>
        </el-table-column>
        <template #empty>
          <el-empty description="暂无数据" />
        </template>
      </el-table>

      <!-- 分页 -->
      <div class="app-pagination">
        <span>共 {{ total }} 条</span>
        <el-pagination
          v-model:current-page="filter.page"
          v-model:page-size="filter.pageSize"
          :total="total"
          :page-sizes="[10, 20, 50]"
          layout="prev, pager, next, jumper"
          background
          @current-change="onSearch"
          @size-change="onSearch"
        />
      </div>
    </div>

    <!-- 重置密码弹窗 -->
    <el-dialog v-model="resetPwdVisible" title="重置密码" width="400px" :close-on-click-modal="false">
      <div class="form-item">
        <label class="form-label required">新密码</label>
        <el-input v-model="resetPwd" placeholder="至少 6 位" />
        <div class="form-tip">提示：演示环境，重置后立即生效</div>
      </div>
      <template #footer>
        <el-button @click="resetPwdVisible = false">取消</el-button>
        <el-button type="primary" @click="onConfirmResetPwd">确认重置</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, reactive, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useUserStore } from '../../../../stores/user.js'
import { useTabsStore } from '../../../../stores/tabs.js'
import { Plus, InfoFilled } from '@element-plus/icons-vue'

const router = useRouter()
const userStore = useUserStore()
const tabs = useTabsStore()

const filter = reactive({ keyword: '', role: '', status: '', page: 1, pageSize: 10 })
const rows = ref([])
const total = ref(0)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const r = await userStore.list({ ...filter })
    rows.value = r.rows
    total.value = r.total
  } catch (e) {
    ElMessage.error(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

function onSearch() { filter.page = 1; load() }
function onReset() {
  filter.keyword = ''; filter.role = ''; filter.status = ''; filter.page = 1
  load()
}

function formatTime(ts) {
  if (!ts) return '-'
  const d = new Date(ts)
  const pad = n => n < 10 ? '0' + n : '' + n
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function openForm(id) {
  const name = id ? 'SystemUserForm' : 'SystemUserForm'
  const tabId = 'user-form-' + (id || 'new')
  const title = id ? '编辑用户' : '新增用户'
  tabs.open({ id: tabId, name, title, path: '/system/user/form', query: id ? { id } : {} })
  router.push({ name, query: id ? { id } : {} })
}

const resetPwdVisible = ref(false)
const resetPwd = ref('123456')
const resetTarget = ref(null)

function openResetPwd(row) {
  resetTarget.value = row
  resetPwd.value = '123456'
  resetPwdVisible.value = true
}
async function onConfirmResetPwd() {
  if (!resetTarget.value) return
  const r = await userStore.resetPassword(resetTarget.value.id, resetPwd.value)
  if (!r.ok) { ElMessage.error(r.message); return }
  ElMessage.success('密码已重置为：' + resetPwd.value)
  resetPwdVisible.value = false
}

async function onToggle(row) {
  const r = await userStore.toggleStatus(row.id)
  if (!r.ok) { ElMessage.error(r.message); return }
  ElMessage.success(`已${r.user.status === 'enabled' ? '启用' : '禁用'}`)
  load()
}

function onDelete(row) {
  ElMessageBox.confirm(`确定要删除用户 <strong>${row.name}</strong> 吗？此操作不可恢复。`, '删除用户', {
    confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning', dangerouslyUseHTMLString: true
  }).then(async () => {
    const r = await userStore.remove(row.id)
    if (!r.ok) { ElMessage.error(r.message); return }
    ElMessage.success('已删除')
    load()
  }).catch(() => {})
}

onMounted(load)
</script>

<style scoped>
/* 操作栏：标题 + 提示（左） / 按钮（右），细分割线（与项目中心同款） */
.page-action-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 16px;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}
.page-title-area {
  display: flex;
  align-items: baseline;
  gap: 16px;
  min-width: 0;
  flex-wrap: wrap;
}
.page-title {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--color-text);
  display: flex;
  align-items: baseline;
  gap: 10px;
}
.page-title .count {
  font-size: 13px;
  font-weight: 400;
  color: var(--color-text-3);
}
.action-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--color-text-3);
}
.action-hint .el-icon { font-size: 14px; }
/* 提示过长换行时，按钮保持靠右 */
.page-action-bar > .el-button { margin-left: auto; }

/* 操作列：与 MCP 中心一致（左对齐小号按钮组） */
.row-actions {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 8px;
}

.app-pagination {
  display: flex; align-items: center; justify-content: flex-end;
  gap: 12px; padding: 14px 16px;
  color: var(--color-text-3);
  font-size: 13px;
}
.app-pagination :deep(.el-pagination) { justify-content: flex-end; }
.form-item { margin-bottom: 16px; }
.form-label { display: block; margin-bottom: 6px; color: var(--color-text-2); font-size: 13px; font-weight: 500; }
.form-label.required::before { content: '*'; color: var(--color-danger); margin-right: 4px; }
.form-tip { color: var(--color-text-3); font-size: 12px; margin-top: 4px; }
</style>
