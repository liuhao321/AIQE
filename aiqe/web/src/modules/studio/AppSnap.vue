<template>
  <main class="project-desk">
    <header class="toolbar">
      <h1>APP 页面采集</h1><span class="muted grow">{{project.currentName}} · Android</span>
      <el-button @click="$router.push('/studio/devices')">设备管理</el-button>
      <el-button :loading="busy" @click="task(()=>load(active?.id))">刷新</el-button>
      <template v-if="project.canWrite">
        <el-button @click="begin(true)">导入快照</el-button>
        <el-button type="primary" @click="begin(false)">采集当前页面</el-button>
      </template>
    </header>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <div class="columns">
      <section class="sheet">
        <div class="toolbar"><h2>采集记录</h2><span class="muted">{{pages.length}}</span></div>
        <el-tree :data="tree" node-key="key" :current-node-key="active?.id" default-expand-all highlight-current :expand-on-click-node="false" @node-click="pickPage" empty-text="暂无快照">
          <template #default="{data}"><span :title="data.label" class="ellipsis">{{data.label}}</span></template>
        </el-tree>
      </section>
      <section class="sheet">
        <div class="toolbar">
          <h2 class="grow">控件树</h2>
          <el-button v-if="project.canWrite" type="primary" size="small" :disabled="!picked.length||busy" @click="save">保存为页面元素 · {{picked.length}}</el-button>
        </div>
        <el-input v-model="search" placeholder="搜索控件名称、类型或定位器" clearable/>
        <div v-if="active" class="muted" style="margin:10px 0">{{active.name}} · {{active.device}} · {{items.length}} 个控件</div>
        <p v-else class="muted">连接设备采集，或导入 UIAutomator XML 和截图。</p>
        <div v-for="x in filtered" :key="x.index" class="control" :class="{selected:focus===x}" :style="{paddingLeft:Math.min(x.depth,7)*10+'px'}" @click="focus=x">
          <el-checkbox v-if="project.canWrite" :model-value="picked.includes(x)" :disabled="!x.selector||existing.has(x.selector)" @change="toggle(x,$event)"/>
          <div><b>{{x.name}}</b> <span class="muted">{{x.kind}}</span>
            <div class="muted">{{x.selector||'无唯一定位器'}} {{existing.has(x.selector)?' · 已保存':''}}</div>
          </div>
        </div>
        <el-empty v-if="items.length&&!filtered.length" description="未匹配控件" :image-size="54"/>
      </section>
      <section class="sheet">
        <div class="toolbar"><h2 class="grow">页面截图</h2>
          <el-button v-if="active&&project.canWrite" link type="danger" @click="remove">删除快照</el-button>
        </div>
        <div v-if="image&&active" class="screen"><img :src="image" alt="Android 页面截图"/><div v-if="mark" class="mark" :style="mark"/></div>
        <el-empty v-else description="暂无截图"/>
      </section>
    </div>
    <el-dialog v-model="open" append-to-body destroy-on-close :title="upload?'导入快照':'采集当前页面'" width="min(480px,96vw)">
      <el-form label-position="top">
        <el-form-item label="模块 / 页面名称" required><el-input v-model.trim="name" maxlength="120" placeholder="如 订单 / 订单详情"/></el-form-item>
        <template v-if="upload">
          <el-form-item label="UIAutomator 控件树（XML）"><input type="file" accept=".xml" @change="xml=$event.target.files[0]"/></el-form-item>
          <el-form-item label="对应截图（PNG / JPEG）"><input type="file" accept=".png,.jpg,.jpeg" @change="photo=$event.target.files[0]"/></el-form-item>
        </template>
        <template v-else>
          <el-form-item label="在线设备" required><el-select v-model="device" placeholder="选择本机 Android 设备"><el-option v-for="d in devices" :key="d.id" :label="d.name" :value="d.id"/></el-select></el-form-item>
          <el-button v-if="!devices.length" link type="primary" @click="$router.push('/studio/devices')">没有在线设备，前往设备管理 →</el-button>
        </template>
        <p>截图和控件树将对项目成员可见。请先确认页面不含敏感信息。</p>
      </el-form>
      <template #footer><el-button @click="open=false">取消</el-button><el-button type="primary" :loading="busy" :disabled="!name||(upload?(!xml||!photo):!device)" @click="capture">{{upload?'导入':'采集'}}</el-button></template>
    </el-dialog>
  </main>
</template>
<script setup>
import {computed,ref,onMounted,onBeforeUnmount} from 'vue'
import {useRoute} from 'vue-router'
import {ElMessage} from 'element-plus'
import {useDesk} from './projectDesk'
const {api,busy,error,task,project}=useDesk()
const route=useRoute(),pages=ref([]),devices=ref([]),active=ref(),image=ref(''),items=ref([]),picked=ref([]),existing=ref(new Set())
const focus=ref(),search=ref(''),open=ref(false),upload=ref(false),device=ref(''),name=ref(''),photo=ref(),xml=ref()
const filtered=computed(()=>items.value.filter(x=>[x.kind,x.selector,x.name].join(' ').toLowerCase().includes(search.value.toLowerCase())))
const tree=computed(()=>{
  const roots=[]
  for(const p of pages.value){
    let children=roots,path=''
    for(const label of p.name.split('/')){
      path+='/'+label
      let dir=children.find(x=>x.key===path)
      if(!dir){dir={key:path,label,children:[]};children.push(dir)}
      children=dir.children
    }
    children.push({key:p.id,label:new Date(p.revision).toLocaleString(),page:p})
  }
  return roots
})
const mark=computed(()=>{
  const box=focus.value?.box
  if(!box?.length||!active.value)return null
  const [x,y,r,b]=box,{width:w,height:h}=active.value
  return {left:100*x/w+'%',top:100*y/h+'%',width:100*(r-x)/w+'%',height:100*(b-y)/h+'%'}
})
let alive=true
function clear(){
  if(image.value)URL.revokeObjectURL(image.value)
  image.value='';items.value=[];picked.value=[];focus.value=null;search.value=''
}
onBeforeUnmount(()=>{alive=false;clear()})
async function select(p){
  clear();active.value=p
  if(!p)return
  const path='/mobile/pages/'+p.id
  const [nodes,file]=await Promise.all([api('get',path),api('get',path+'/image',{responseType:'blob'})])
  if(!alive)return
  items.value=nodes.map((x,index)=>({...x,index}))
  image.value=URL.createObjectURL(file)
}
function pickPage(data){if(data.page)task(()=>select(data.page))}
function toggle(x,checked){picked.value=checked?[...picked.value,x]:picked.value.filter(v=>v!==x)}
async function load(id){
  const [list,els]=await Promise.all([api('get','/mobile/pages'),api('get','/assets/element')])
  pages.value=list
  existing.value=new Set(els.filter(x=>x.source==='app:element').map(x=>x.selector))
  await select(list.find(x=>x.id===id)||list[0])
}
function begin(importing){
  upload.value=importing;name.value='';xml.value=photo.value=null;device.value=''
  if(importing){open.value=true;return}
  task(async()=>{
    const data=await api('get','/mobile/devices')
    if(data.error)throw Error(data.error)
    devices.value=data.items.filter(d=>d.enabled&&!d.node&&data.detected.some(x=>x.state==='device'&&x.serial===d.serial))
    device.value=(devices.value.find(d=>d.id===route.query.device)||devices.value[0])?.id||''
    open.value=true
  })
}
function capture(){
  task(async()=>{
    let saved
    if(upload.value){
      const form=new FormData()
      form.append('name',name.value);form.append('xml',xml.value);form.append('image',photo.value)
      saved=await api('post','/mobile/import',form)
    }else saved=await api('post','/mobile/capture/'+device.value,null,{query:{name:name.value}})
    open.value=false
    await load(saved.id)
  })
}
function save(){
  task(async()=>{
    for(const x of picked.value){
      if(existing.value.has(x.selector))continue
      await api('put','/assets/element',{name:(active.value.name+' · '+x.name).slice(0,100),selector:x.selector,source:'app:element',pages:[active.value.id]})
      existing.value.add(x.selector)
    }
    picked.value=[]
    ElMessage.success('已保存到 APP 页面元素')
  })
}
function remove(){
  task(async()=>{
    await api('del','/mobile/pages/'+active.value.id,{query:{revision:active.value.revision}})
    await load()
  },'删除本次截图和控件树？已保存的页面元素会保留。')
}
onMounted(()=>task(()=>load()))
</script>
<style scoped>
.columns{display:grid;grid-template-columns:minmax(190px,22%) minmax(260px,1fr) minmax(230px,36%);gap:12px}
.columns .sheet{max-height:calc(100vh - 255px);overflow:auto;min-height:350px}
.ellipsis{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-size:13px}
.control{display:flex;gap:10px;align-items:center;padding:9px 4px;border-bottom:1px solid var(--el-border-color-lighter);cursor:pointer;font-size:13px;overflow-wrap:anywhere}
.control:hover,.control.selected{background:var(--el-color-primary-light-9)}
.screen{position:relative;width:100%;max-width:390px;margin:auto}
.screen img{width:100%;display:block}
.mark{position:absolute;outline:2px solid var(--el-color-primary);background:#00aaff22;pointer-events:none}
@container(max-width:750px){.columns{grid-template-columns:1fr}.columns .sheet{min-height:auto}}
</style>
