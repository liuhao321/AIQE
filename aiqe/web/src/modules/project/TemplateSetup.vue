<template>
  <el-dialog :model-value="true" title="初始化工作空间" width="min(600px,94vw)" append-to-body @close="emit('close')">
    <div v-loading="busy">
      <p>{{ project.currentName }} · 仅补齐缺少的目录和文件，已有内容会保留。</p>

      <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      <div v-if="rows" class="preview">
        <p>预计新增 {{ rows.filter(r=>!r.exists).length }} 项</p>
        <div class="bar" v-for="r in rows" :key="r.path">
          <code>{{ r.path }}</code><el-tag size="small" :type="r.exists?'info':'success'">{{ r.exists?'保留':'新增' }}</el-tag>
        </div>
      </div>
    </div>
    <template #footer>
      <el-button @click="emit('close')">取消</el-button>
      <el-button :disabled="busy" @click="run(false)">预览</el-button>
      <el-button type="primary" :disabled="!rows || busy" @click="run(true)">确认初始化</el-button>
    </template>
  </el-dialog>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import {useCurrentProjectStore} from '../../stores/currentProject.js'
import {projectTeam} from './team.js'

const emit=defineEmits(['close','created'])
const project=useCurrentProjectStore(), api=projectTeam(project.currentProjectId)
const rows=ref(null),busy=ref(true),error=ref('')
async function run(apply){
  busy.value=true;error.value=''
  try{
    const data=await api.init({apply})
    rows.value=data.rows
    if(apply){ElMessage.success('已补齐 '+data.created.length+' 项');emit('created');emit('close')}
  }catch(e){rows.value=null;error.value=e.message}
  finally{busy.value=false}
}
onMounted(()=>run(false))
</script>
<style scoped>
.bar{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:8px 0}
.preview{max-height:35vh;overflow:auto;background:var(--bg-surface-2);padding:12px;border-radius:8px}
p,.el-select{margin-bottom:12px}
code{overflow-wrap:anywhere}
</style>
