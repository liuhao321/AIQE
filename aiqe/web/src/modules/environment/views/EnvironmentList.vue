<template>
  <main class="env-page">
    <header>
      <div class="lead">
        <h1>环境与变量</h1>
        <p>当前项目 <strong>{{ project.currentName }}</strong> · {{ list.length }} 个环境</p>
      </div>
      <el-button @click="router.push('/project-center')">项目列表</el-button>
      <el-button v-if="project.canManage" :icon="Plus" type="primary" @click="edit()">新增环境</el-button>
    </header>
    <el-alert v-if="error" type="error" :closable="false" :title="error">
      <el-button link type="primary" @click="load()">重新加载</el-button>
    </el-alert>
    <section v-loading="loading" class="environment">
      <nav aria-label="选择环境">
        <button v-for="env in list" :key="env.key" :aria-pressed="selected===env.key" @click="selected=env.key">
          {{ env.name }}
          <el-tag v-if="env.isDefault" type="warning" size="small">默认</el-tag>
          <el-tag v-if="!env.enabled" type="info" size="small">已禁用</el-tag>
        </button>
      </nav>
      <div v-if="active" class="context">
        <div class="lead">
          <h2>{{ active.name }} <code>{{ active.key }}</code></h2>
          <p>{{ active.description || '暂无环境说明' }}</p>
        </div>
        <div class="actions">
          <template v-if="project.canManage">
          <el-button link type="primary" @click="edit(active)">编辑环境</el-button>
          <el-button v-if="!active.isDefault" link type="primary" :disabled="!active.enabled || saving" @click="change('setDefault')">设为默认</el-button>
          <el-button v-if="!active.isDefault" link :disabled="saving" @click="change('toggle')">{{ active.enabled ? '禁用' : '启用' }}</el-button>
          <el-button v-if="!active.isDefault" link type="danger" :disabled="saving" @click="change('remove')">删除</el-button>
          </template>
          <el-button v-if="active.enabled && project.environment!==selected" plain @click="project.selectEnvironment(selected)">用作当前环境</el-button>
          <el-tag v-if="project.environment===selected" type="success">当前使用</el-tag>
        </div>
      </div>
      <el-empty v-else-if="!loading && !error" description="暂无环境，请先新增环境"/>
    </section>
    <section v-if="active && project.canWrite">
      <VariableEditor :key="pid+':'+active.key" :project-id="pid" :env="active" @updated="load(selected)"/>
    </section>
    <el-dialog v-model="visible" :title="editing ? '编辑环境' : '新增环境'" width="min(480px,94vw)" append-to-body :close-on-click-modal="false">
      <el-form label-position="top" @submit.prevent="save">
        <el-form-item required label="环境标识">
          <el-input v-model="form.key" :disabled="editing" placeholder="仅限英文字母，如 staging" maxlength="64"/>
        </el-form-item>
        <el-form-item required label="环境名称">
          <el-input v-model="form.name" placeholder="如 预发布环境" maxlength="64"/>
        </el-form-item>
        <el-form-item label="用途说明"><el-input v-model="form.description" type="textarea" :rows="3" maxlength="500"/></el-form-item>
        <el-form-item v-if="!editing" label="复制变量结构（仅名称和说明）">
          <el-select v-model="form.source" clearable placeholder="留空时不复制"><el-option v-for="e in list" :key="e.key" :value="e.key" :label="e.name"/></el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible=false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { envApi } from '../../../api/environment.js'
import VariableEditor from '../../../components/dialogs/EnvVarDialog.vue'

const project=useCurrentProjectStore(), router=useRouter(), route=useRoute()
const pid=project.currentProjectId
const list=ref([]), selected=ref(''), loading=ref(false), error=ref('')
const active=computed(()=>list.value.find(e=>e.key===selected.value))
const form=ref({}), visible=ref(false), editing=ref(false), saving=ref(false)
let request=0
async function load(preferred) {
  const seq=++request
  loading.value=true
  try {
    const r=await envApi.list(pid)
    if (seq!==request || project.currentProjectId!==pid) return
    if (!r.ok) throw new Error(r.message)
    list.value=r.data
    project.syncEnvironments(pid,list.value)
    const next=list.value.find(e=>e.key===(preferred || project.environment)) || list.value.find(e=>e.isDefault) || list.value[0]
    selected.value=next?.key || ''
    error.value=''
  } catch(e) {
    if (seq===request) error.value=e.message || '环境加载失败'
  } finally {if (seq===request) loading.value=false}
}
function edit(env) {
  editing.value=!!env
  form.value={key:env?.key || '',name:env?.name || '',description:env?.description || ''}
  visible.value=true
}
async function submit(operation,preferred) {
  if (saving.value || project.currentProjectId!==pid) return
  saving.value=true
  try {
    const r=await operation()
    if (!r.ok) throw new Error(r.message)
    if (project.currentProjectId!==pid) return
    visible.value=false
    ElMessage.success(r.message || '环境已更新')
    await load(preferred)
  } catch(e) {ElMessage.error(e.message || '操作失败')}
  finally {saving.value=false}
}
function save() {
  const {key,name,description}=form.value
  if (!/^[a-zA-Z]+$/.test(key) || !name.trim()) return ElMessage.warning('请填写英文环境标识和环境名称')
  const data={name:name.trim(),description:description.trim()}
  submit(()=>editing.value ? envApi.update(pid,key,data) : envApi.create(pid,{key,...data,copyStructureFrom:form.value.source || undefined}),key)
}
async function change(action) {
  const {key,name}=active.value
  if (action==='remove') {
    try {
      await ElMessageBox.confirm('将移除「'+project.currentName+'」下的环境「'+name+'」及全部变量值，删除后无法恢复。','删除环境',
        {type:'warning',confirmButtonText:'确认删除',cancelButtonText:'取消'})
    } catch {return}
  }
  await submit(()=>envApi[action](pid,key),key)
}
watch(()=>project.environment,key=>{
  if (project.currentProjectId===pid && list.value.some(e=>e.key===key)) selected.value=key
})
onMounted(()=>load(route.query.env))
</script>

<style scoped>
.env-page { padding:22px; gap:16px; overflow:auto; }
.env-page > * { flex:none; }
header,nav,.context,.actions,nav button { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.lead { margin-right:auto; min-width:0; overflow-wrap:anywhere; }
h1 { font-size:22px; }
h2 { font-size:16px; }
p { font-size:13px; color:var(--color-text-2); margin-top:6px; line-height:1.6; }
strong { color:var(--color-primary); }
section { min-width:0; padding:18px; border-radius:var(--radius-lg); border:1px solid var(--color-border); background:var(--bg-surface-2); }
nav { padding-bottom:14px; border-bottom:1px solid var(--color-border); }
nav button { gap:6px; padding:8px 13px; background:var(--bg-surface); border:1px solid var(--color-border); color:var(--color-text-2); border-radius:8px; cursor:pointer; font-size:14px; max-width:100%; overflow-wrap:anywhere; }
nav button[aria-pressed=true],nav button:hover { color:var(--color-primary); border-color:currentColor; background:var(--bg-hover); }
.context { margin-top:16px; }
code { margin-left:6px; color:var(--color-text-2); font-size:13px; font-weight:400; }
.el-button { margin-left:0; }
</style>
