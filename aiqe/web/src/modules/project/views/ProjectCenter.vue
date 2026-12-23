<template>
  <main class="projects">
    <header>
      <div><h1>项目列表 <small>{{ projects.length }} 个项目</small></h1>
        <p>登录默认进入 <strong>{{ preferred?.name || '—' }}</strong>，当前正在使用 <strong>{{ currentStore.currentName || '—' }}</strong></p>
      </div>
      <el-button :icon="Refresh" :loading="loading" @click="load">刷新</el-button>
      <el-button type="primary" :icon="Plus" @click="openCreate">新建项目</el-button>
    </header>
    <section ref="container">
      <div class="filters">
        <el-input v-model="search" placeholder="搜索项目名称或说明" :prefix-icon="Search" clearable/>
        <el-button text type="primary" :disabled="!currentStore.isSet" @click="router.push('/environment')">当前项目的环境与变量 →</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" empty-text="没有匹配的项目" stripe>
        <el-table-column label="项目名称" :min-width="compact ? 126 : 200">
          <template #default="{row}">
            <div class="name"><el-icon><Folder/></el-icon><strong>{{ row.name }}</strong>
              <el-tag v-if="row.id===currentStore.currentProjectId" size="small" type="success">当前</el-tag>
              <el-tag v-if="row.isDefault" size="small" type="warning">默认</el-tag>
            </div>
            <p>{{ row.role }} · {{ row.memberCount }} 位直接成员</p>
            <p v-if="row.description">{{ row.description }}</p>
            <p v-if="compact" class="path">{{ row.workspaceLabel }}</p>
          </template>
        </el-table-column>
        <el-table-column v-if="!compact" label="项目目录" prop="workspaceLabel" min-width="165" show-overflow-tooltip/>
        <el-table-column label="操作" fixed="right" :width="compact ? 150 : 212">
          <template #default="{row}">
            <div class="actions" :class="{ compact }">
              <el-button link type="primary" @click="switchProject(row.id)">{{ row.id===currentStore.currentProjectId?'仪表盘':'切换' }}</el-button>
              <el-button link type="primary" :disabled="row.isDefault || saving" @click="makeDefault(row)">设为默认</el-button>
              <el-tooltip content="请先将其他项目设为默认" :disabled="!row.isDefault">
                <span><el-button link type="danger" :disabled="!manage(row) || row.isDefault || saving" @click="remove(row)">删除</el-button></span>
              </el-tooltip>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </section>
    <el-dialog v-model="visible" title="新建项目" width="min(520px,94vw)" append-to-body :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent="save">
        <el-form-item label="项目名称" required>
          <el-input v-model="form.name" maxlength="100" show-word-limit placeholder="输入项目名称"/>
        </el-form-item>
        <el-form-item label="项目说明"><el-input v-model="form.description" type="textarea" :rows="3" maxlength="2000"/></el-form-item>
        <p>系统按项目名称创建并初始化独立工作空间，创建后无法在列表中改名。</p>
        <el-checkbox v-model="form.makeDefault">设为我的默认项目</el-checkbox>
      </el-form>
      <template #footer><el-button @click="visible=false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!form.name.trim()" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Folder, Plus, Refresh, Search } from '@element-plus/icons-vue'
import { projectApi } from '../../../api/project.js'
import { useCompactTable } from '../../../composables/useCompactTable.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'


const manage=row=>['负责人','管理员'].includes(row.role)
const router = useRouter()
const { container, compact } = useCompactTable(665)
const currentStore = useCurrentProjectStore()
const switchProject = inject('switchProject')
const projects = computed(()=>currentStore.projects)
const preferred = computed(()=>projects.value.find(p=>p.isDefault) || projects.value[0])
const search=ref(''), saving=ref(false), loading=ref(false), visible=ref(false)
const form=ref({name:'',description:'',makeDefault:false})
const rows = computed(()=>projects.value.filter(p=>
  [p.name,p.description].some(v=>(v||'').toLowerCase().includes(search.value.trim().toLowerCase()))))
let request = 0
async function load() {
  const seq = ++request
  loading.value = true
  try {
    const list = await projectApi.list()
    if (seq===request) currentStore.setProjects(list)
  } catch(e) { ElMessage.error(e.message || '加载失败') }
  finally { if(seq===request) loading.value=false }
}
function openCreate() {
  form.value={name:'',description:'',makeDefault:false}
  visible.value=true
}
async function submit(action) {
  if (saving.value) return
  saving.value=true
  try {
    const result = await action()
    if (!result.ok) throw new Error(result.message || '操作失败')
    visible.value=false
    ElMessage.success(result.message || '项目已保存')
    search.value=''
    await load()
    if (!currentStore.isSet) await router.replace('/dashboard')
  } catch(e) { ElMessage.error(e.message || '操作失败') }
  finally { saving.value=false }
}
function save() {
  if (!form.value.name.trim()) return
  const data = {...form.value, name:form.value.name.trim()}
  return submit(()=>projectApi.add(data))
}
async function makeDefault(row) {
  try {
    await ElMessageBox.confirm('你下次登录时将进入「'+row.name+'」。其他成员的默认项目和当前选择保持不变。','设为我的默认项目',
      {confirmButtonText:'设为默认',cancelButtonText:'取消'})
  } catch {return}
  await submit(()=>projectApi.setDefault(row.id))
}
async function remove(row) {
  try {
    await ElMessageBox.confirm('删除项目「'+row.name+'」后将从列表移除，保留工作目录中的文件。','删除项目',
      {confirmButtonText:'确认删除',cancelButtonText:'取消',type:'warning'})
  } catch {return}
  await submit(()=>projectApi.remove(row.id))
}
onMounted(load)
</script>

<style scoped>
.projects { padding:22px; gap:18px; overflow:auto; }
.projects > * { flex:none; }
header,.filters,.name,.actions { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
header div { margin-right:auto; }
h1 { font-size:22px; }
h1 small { margin-left:8px; }
p,small { font-weight:400; color:var(--color-text-2); font-size:13px; margin-top:5px; line-height:1.6; }
p strong { color:var(--color-text); }
.name { gap:6px; overflow-wrap:anywhere; }
.name .el-icon { color:var(--color-primary); }
section { min-width:0; border:1px solid var(--color-border); border-radius:var(--radius-lg); padding:16px; background:var(--bg-surface-2); }
.filters { margin-bottom:16px; justify-content:space-between; }
.filters .el-input { width:min(100%,280px); }
.actions { gap:14px; flex-wrap:nowrap; }
.actions.compact { display:grid; grid-template-columns:auto auto; justify-items:start; gap:10px; }
.path { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:12px; direction:rtl; text-align:left; }
.actions .el-button,header .el-button { margin:0; }
</style>
