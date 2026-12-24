<template>
  <main class="collection">
    <header>
      <h1>页面采集</h1>
      <el-tag v-if="running" type="success">{{ state }}</el-tag>
      <span v-if="running">在浏览器悬浮窗点击 SNAP 保存，点击「结束录制」退出</span>
      <el-button :icon="Refresh" @click="refresh()">刷新</el-button>
      <el-button :disabled="!selected" @click="$router.push({path:'/automation/web/element',query:{page:selected}})">提取页面元素</el-button>
      <el-button :disabled="!selected" @click="$router.push({path:'/automation/web',query:{page:selected}})">测试设计</el-button>
      <el-button v-if="running" type="danger" :loading="stopping" @click="stop">停止录制</el-button>
      <el-button v-else type="primary" :icon="VideoCamera" :disabled="!pid || !admin || busy" @click="open=true">开始录制</el-button>
    </header>
    <el-alert v-if="error || (state && !running)" :title="error || state" type="error" :closable="false"/>
    <div class="workspace" v-loading="loading">
      <aside>
        <h2>采集记录 <span>{{ items.length }}</span></h2>
        <el-tree :data="tree" node-key="id" :current-node-key="selected"
          :indent="14" :default-expanded-keys="expanded" empty-text="暂无采集记录"
          @node-click="choose" @node-expand="expand" @node-collapse="collapse">
          <template #default="{node,data}">
            <div class="branch" :class="{active:data.key===selected}" :title="data.key ? data.key : data.label">
              <el-icon><Picture v-if="data.key"/><FolderOpened v-else-if="node.expanded"/><Folder v-else/></el-icon>
              <span>{{ data.label }}</span>
              <small v-if="!data.key">{{ data.count }}</small>
            </div>
          </template>
        </el-tree>
      </aside>
      <section v-loading="reading">
        <h2>DOM 树 <span>ARIA 快照</span></h2>
        <el-empty v-if="!items.length" :description="running?'等待第一次 SNAP 采集':'暂无采集记录'"/>
        <el-alert v-else-if="detailError" type="error" :title="detailError" :closable="false"/>
        <template v-else-if="detail">
          <pre>{{ detail.content || '此页面没有可访问性节点' }}</pre>
        </template>
      </section>
      <section class="shot" v-loading="reading">
        <h2>页面截图</h2>
        <template v-if="detail">
          <el-image :src="detail.image" :preview-src-list="[detail.image]" preview-teleported fit="contain" alt="页面截图"/>
          <p v-if="detail.desc">{{ detail.desc }}</p>
          <p v-if="detail.url">{{ detail.url }}</p>
        </template>
        <el-empty v-else-if="!reading" description="暂无截图"/>
      </section>
    </div>
    <el-dialog v-model="open" title="开始页面采集" append-to-body width="min(480px,94vw)" @closed="validation=''">
      <el-form label-position="top" @submit.prevent="start">
        <el-form-item label="目标页面 URL" :error="validation">
          <el-input v-model="url" placeholder="https://test.example.com/login" autofocus clearable @input="validation=''"/>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="open=false">取消</el-button>
        <el-button type="primary" :loading="busy" @click="start">开始录制</el-button>
      </template>
    </el-dialog>
  </main>
</template>
<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { Refresh, VideoCamera, Folder, FolderOpened, Picture } from '@element-plus/icons-vue'
import { http } from '../../../api/http.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
import { useAuthStore } from '../../../stores/auth.js'

const project=useCurrentProjectStore(), auth=useAuthStore()
const pid=computed(()=>project.currentProjectId)
const admin=computed(()=>auth.currentUser?.role==='超级管理员')
const base='/page-snapshots'
const open=ref(false), url=ref(''), validation=ref(''), busy=ref(false), stopping=ref(false)
const items=ref([]), selected=ref(''), detail=ref(null), state=ref('')
const running=computed(()=>['启动中','采集中'].includes(state.value))
const loading=ref(false), reading=ref(false), error=ref(''), detailError=ref('')
let timer, listSeq=0, detailSeq=0
const expanded=ref([])
// 按磁盘目录还原层级，兼容旧版用连字符拆分后写入的目录。
const tree=computed(()=>{
  const roots=[], folders=new Map()
  for(const item of items.value){
    let children=roots, path=''
    for(const label of item.key.split('/').slice(0,-2)){
      path+=label+'/'
      if(!folders.has(path)){
        const folder={id:path,label,count:0,children:[]}
        folders.set(path,folder)
        children.push(folder)
      }
      const folder=folders.get(path)
      folder.count++
      children=folder.children
    }
    children.push({id:item.key,key:item.key,label:new Date(item.started).toLocaleString('zh-CN',{hour12:false})})
  }
  return roots
})
function expand(data){
  if(!expanded.value.includes(data.id))expanded.value.push(data.id)
}
function collapse(data){
  expanded.value=expanded.value.filter(id=>!id.startsWith(data.id))
}
function choose(data){
  if(data.key)select(data.key)
}

async function select(key){
  const seq=++detailSeq
  selected.value=key
  detail.value=null
  detailError.value=''
  reading.value=!!key
  if(!key)return
  try {
    const r=await http.get(base+'/detail',{query:{projectId:pid.value,key}})
    if(!r.ok)throw Error(r.message)
    if(seq===detailSeq)detail.value=r.data
  } catch(e){
    if(seq===detailSeq)detailError.value=e.message
  } finally {
    if(seq===detailSeq)reading.value=false
  }
}
async function refresh(poll=false){
  clearTimeout(timer)
  const seq=++listSeq
  if(!pid.value)return
  loading.value=!poll
  try {
    const r=await http.get(base,{query:{projectId:pid.value}})
    if(seq!==listSeq)return
    if(!r.ok)throw Error(r.message)
    error.value=''
    const previous=items.value[0]?.key
    if(!poll || JSON.stringify(items.value)!==JSON.stringify(r.data.items))items.value=r.data.items
    state.value=r.data.state
    const newest=items.value[0]?.key || ''
    if(newest!==previous || !items.value.some(i=>i.key===selected.value)){
      let path=''
      for(const name of newest.split('/').slice(0,-2)){
        path+=name+'/'
        expand({id:path})
      }
      select(newest)
    }
    else if(!poll)select(selected.value)
  } catch(e){
    if(seq===listSeq)error.value=e.message
  } finally {
    if(seq===listSeq){
      loading.value=false
      if(running.value)timer=setTimeout(()=>refresh(true),2000)
    }
  }
}
async function start(){
  if(busy.value || running.value)return
  let target
  try {
    target=new URL(url.value.trim())
    if(!['http:','https:'].includes(target.protocol)||target.username||target.password)throw Error()
  }catch{
    validation.value='请输入有效的 HTTP 或 HTTPS 页面地址'
    return
  }
  const projectId=pid.value
  busy.value=true
  try {
    const r=await http.post(base+'/start',{url:target.href},{query:{projectId}})
    if(projectId!==pid.value)return
    if(!r.ok)throw Error(r.message)
    open.value=false
    state.value='启动中'
    refresh(true)
  }catch(e){
    if(projectId===pid.value)validation.value=e.message
  }finally{busy.value=false}
}
async function stop(){
  if(stopping.value)return
  stopping.value=true
  try{
    const r=await http.post(base+'/stop',undefined,{query:{projectId:pid.value}})
    if(!r.ok)throw Error(r.message)
    state.value=''
    await refresh()
  }catch(e){error.value=e.message}
  finally{stopping.value=false}
}
watch(pid,()=>{
  open.value=false
  state.value=url.value=error.value=''
  items.value=[]
  expanded.value=[]
  select('')
  refresh()
},{immediate:true})
onBeforeUnmount(()=>{clearTimeout(timer);listSeq++;detailSeq++})
</script>
<style scoped>
.collection{display:flex;flex-direction:column;gap:16px;padding:22px;overflow:auto}
header{display:flex;align-items:center;flex-wrap:wrap;gap:12px}
h1{font-size:22px;margin:0 auto 0 0}
h2{font-size:15px;margin:0 0 14px}
span,time,p{color:var(--color-text-2);font-size:13px;font-weight:400}
.workspace{display:grid;grid-template-columns:clamp(232px,21%,320px) minmax(0,4fr) minmax(0,6fr);flex:1;min-height:380px;background:var(--bg-surface-2);border:1px solid var(--color-border);border-radius:var(--radius-lg);overflow:hidden}
aside,section{padding:16px;overflow:auto;min-width:0;overflow-wrap:anywhere}
aside{border-right:1px solid var(--color-border);padding:16px 10px}
aside h2{padding-left:10px}
aside :deep(.el-tree){background:transparent;min-width:max-content;--el-tree-node-content-height:34px}
aside :deep(.el-tree-node__content){border-radius:6px}
aside :deep(.el-tree-node__content:has(.active)){background:var(--bg-hover);box-shadow:inset 3px 0 var(--color-primary)}
.branch{display:flex;align-items:center;gap:6px;flex:1;padding-right:8px;white-space:nowrap}
.branch span{color:var(--color-text)}
.branch small{margin-left:auto;color:var(--color-text-2)}
.shot{border-left:1px solid var(--color-border)}
p{margin:12px 0}
.el-image{width:100%;border:1px solid var(--color-border);border-radius:8px;box-sizing:border-box}
pre{margin:0;white-space:pre;overflow:auto;max-height:65vh;font:13px/1.75 Consolas,monospace}
@media(max-width:850px){.workspace{display:block;overflow:auto}aside{max-height:190px;border-bottom:1px solid var(--color-border)}}
</style>
