<template>
  <main class="details" v-loading="busy">
    <header>
      <div><h1>{{ route.meta.title }}</h1><p>{{ project.currentName }} · {{ project.currentProject.role }}</p></div>
      <el-button @click="load">刷新</el-button>
      <el-button v-if="canEdit" type="primary" @click="edit()">添加成员</el-button>
    </header>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <section>
      <h2>直接成员 · {{ rows.length }}</h2>
      <p>仅 admin 账号可添加、调整和移除成员。其他项目成员可查看名单。</p>
      <el-table :data="rows" empty-text="暂无直接成员">
        <el-table-column label="成员" min-width="155"><template #default="{row}"><b>{{ row.name }}</b><p>{{ row.username }}</p></template></el-table-column>
        <el-table-column label="角色" min-width="115"><template #default="{row}"><el-tag>{{ row.role }}</el-tag></template></el-table-column>
        <el-table-column label="操作" v-if="canEdit" width="154" fixed="right">
          <template #default="{row}">
            <template v-if="row.role!=='负责人' && row.id!==auth.currentUser.id">
              <el-button link type="primary" @click="edit(row)">改角色</el-button>
              <el-popconfirm :title="'移除 '+row.name+' 的项目权限？'" @confirm="save(()=>api.remove(row.id))"><template #reference><el-button link type="danger">移除</el-button></template></el-popconfirm>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </section>
    <el-dialog v-model="dialog" :title="form.id?'修改成员角色':'添加项目成员'" width="min(460px,94vw)" append-to-body>
      <el-form label-position="top" :disabled="!canEdit" @submit.prevent>
        <el-form-item label="平台账号" required>
          <el-input v-if="form.id" :model-value="form.username" disabled/>
          <el-select v-else v-model="form.username" filterable placeholder="搜索姓名或平台账号" no-data-text="暂无可添加的已启用账号">
            <el-option v-for="u in options" :key="u.id" :value="u.username" :label="u.name+'（'+u.username+'）'"/>
          </el-select>
        </el-form-item>
        <el-form-item label="项目角色" required>
          <el-select v-model="form.role"><el-option v-for="r in ['管理员','测试开发','测试人员','只读']" :key="r" :value="r"/></el-select>
        </el-form-item>
        <p v-if="!form.id">仅列出已启用且未加入项目的普通账号。超级管理员已拥有全部项目的管理权限。</p>
      </el-form>
      <template #footer>
        <el-button @click="dialog=false">关闭</el-button>
        <el-button v-if="canEdit" type="primary" :loading="busy" :disabled="!form.username || busy" @click="save(()=>api.assign({username:form.username,role:form.role}))">保存</el-button>
      </template>
    </el-dialog>
  </main>
</template>
<script setup>
import {ref,onMounted,computed} from 'vue'
import {useRoute} from 'vue-router'
import {ElMessage} from 'element-plus'
import {useAuthStore} from '../../../stores/auth.js'
import {useCurrentProjectStore} from '../../../stores/currentProject.js'
import {projectTeam} from '../team.js'


const auth=useAuthStore(), project=useCurrentProjectStore(), route=useRoute()
const canEdit=computed(()=>auth.currentUser?.username==='admin')
const pid=project.currentProjectId,api=projectTeam(pid)
const rows=ref([]), options=ref([]), form=ref({}), busy=ref(false), error=ref(''), dialog=ref(false)
async function load(){
  busy.value=true
  try {
    rows.value=await api.members()
    options.value=canEdit.value?await api.options():[]
    const active=project.currentProject
    if(active && active.id===pid)active.memberCount=rows.value.length
    error.value=''
  }catch(e){error.value=e.message}
  finally{busy.value=false}
}
function edit(row){
  form.value=row?{...row}:{username:'',role:'测试人员'}
  dialog.value=true
}
async function save(fn){
  if(busy.value)return
  busy.value=true
  try{await fn();dialog.value=false;ElMessage.success('已保存');await load()}
  catch(e){ElMessage.error(e.message)}
  finally{busy.value=false}
}
onMounted(load)
</script>
<style scoped>
.details{padding:22px;overflow:auto;gap:18px}
.details>*{flex:none}
header{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
header>div{margin-right:auto}
h1{font-size:22px} h2{font-size:16px;margin-bottom:12px}
section{background:var(--bg-surface-2);border:1px solid var(--color-border);border-radius:14px;padding:20px}
p{font-size:13px;color:var(--color-text-2);margin:6px 0;overflow-wrap:anywhere}
.el-form{max-width:600px;margin-top:18px}
</style>
