<template>
  <main class="project-desk">
    <header class="toolbar">
      <h1>设备管理</h1><span class="muted grow">{{project.currentName}} · Android</span>
      <el-button @click="$router.push('/studio/node')">执行节点</el-button>
      <el-button @click="task(load)" :loading="busy">刷新设备</el-button>
      <el-button v-if="project.canManage" type="primary" @click="edit()">添加设备</el-button>
    </header>
    <el-alert v-if="error||info.error" :title="error||info.error" type="warning" :closable="false"/>
    <section class="sheet">
      <div class="toolbar"><h2 class="grow">项目设备 · {{info.items.length}}</h2>
        <el-button link type="primary" @click="$router.push('/studio/app-snap')">页面采集 →</el-button>
      </div>
      <el-table :data="info.items" empty-text="尚未登记 Android 设备">
        <el-table-column label="名称 / 序列号" min-width="180"><template #default="{row}"><b>{{row.name}}</b><div class="muted">{{row.serial}}</div></template></el-table-column>
        <el-table-column label="连接方式" min-width="165"><template #default="{row}">{{row.node?node(row)?.name||'节点不可用':'本机 ADB'}}</template></el-table-column>
        <el-table-column label="状态" min-width="134"><template #default="{row}"><el-tag :type="status(row)==='在线'?'success':'info'">{{status(row)}}</el-tag></template></el-table-column>
        <el-table-column label="应用包名" min-width="160"><template #default="{row}">{{row.package||'—'}}</template></el-table-column>
        <el-table-column label="操作" min-width="210"><template #default="{row}">
          <el-button v-if="status(row)==='在线' && project.canWrite" link type="primary" @click="$router.push({path:'/studio/app-snap',query:{device:row.id}})">采集</el-button>
          <template v-if="project.canManage && (info.canDiscover||row.node)">
            <el-button link @click="edit(row)">编辑</el-button>
            <el-button link @click="save({...row,enabled:!row.enabled})">{{row.enabled?'停用':'启用'}}</el-button>
            <el-button link type="danger" @click="remove(row)">解绑</el-button>
          </template>
        </template></el-table-column>
      </el-table>
      <p class="muted">本机设备用于采集。远程执行需在节点上启动 Appium 和执行器，启动参数 --udid 须与登记序列号一致。节点心跳仅表示执行器已连接。</p>
    </section>
    <section v-if="info.canDiscover" class="sheet" style="margin-top:16px">
      <h2>平台主机检测到的设备</h2>
      <p v-if="!info.detected.length" class="muted">未检测到设备。连接手机并允许 USB 调试，或启动 Android 模拟器后刷新。</p>
      <div v-for="d in info.detected" :key="d.serial" class="toolbar" style="margin:12px 0 0">
        <b>{{d.model||'Android'}}</b><code class="grow">{{d.serial}}</code>{{states[d.state]}}
        <el-button v-if="!info.items.some(x=>!x.node&&x.serial===d.serial)" @click="edit(null,d)">登记到项目</el-button>
      </div>
    </section>
    <el-dialog v-model="open" :title="form.id?'编辑设备':'添加设备'" width="min(500px,95vw)" append-to-body>
      <el-form label-position="top">
        <el-form-item label="设备名称" required><el-input v-model="form.name" maxlength="80" placeholder="如 回归测试机"/></el-form-item>
        <el-form-item label="连接方式"><el-radio-group v-model="remote" :disabled="!!form.id" @change="form.serial='';form.node=''">
          <el-radio-button v-if="info.canDiscover" :value="false">本机 ADB</el-radio-button><el-radio-button :value="true">远程执行节点</el-radio-button>
        </el-radio-group></el-form-item>
        <el-form-item v-if="remote" label="执行节点" required><el-select v-model="form.node" placeholder="请先在系统管理登记节点">
          <el-option v-for="n in nodes" :key="n.id" :label="n.name" :value="n.id" :disabled="!n.enabled"/>
        </el-select></el-form-item>
        <el-form-item label="设备序列号 / UDID" required>
          <el-input v-if="remote" v-model.trim="form.serial" placeholder="与执行器 --udid 一致"/>
          <el-select v-else v-model="form.serial" placeholder="从 ADB 设备中选择"><el-option v-for="d in info.detected" :key="d.serial" :value="d.serial" :label="d.serial+' · '+states[d.state]"/></el-select>
        </el-form-item>
        <el-form-item label="应用包名"><el-input v-model.trim="form.package" placeholder="如 com.example.app，选填"/></el-form-item>
      </el-form>
      <template #footer><el-button @click="open=false">取消</el-button><el-button type="primary" :loading="busy" :disabled="!form.name?.trim()||!form.serial||(remote&&!form.node)" @click="save(form)">保存</el-button></template>
    </el-dialog>
  </main>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import {useDesk} from './projectDesk'
const {api,busy,error,task,project}=useDesk()
const info=ref({items:[],detected:[]}),nodes=ref([]),open=ref(false),remote=ref(false),form=ref({})
const states={device:'在线',offline:'离线',unauthorized:'待授权'}
const node=row=>nodes.value.find(n=>n.id===row.node)
function status(row){
  if(!row.enabled)return '已停用'
  if(!row.node)return states[info.value.detected.find(x=>x.serial===row.serial)?.state]||'未连接'
  const n=node(row)
  return !n?.enabled?'节点不可用':Date.now()-n.lastSeen<120000?'节点近期在线':'暂无节点心跳'
}
async function load(){
  const [inventory,workers]=await Promise.all([api('get','/mobile/devices'),api('get','/assets/node')])
  info.value=inventory
  nodes.value=workers
}
function edit(row,d){
  remote.value=row?!!row.node:!info.value.canDiscover
  form.value=row?{...row}:{name:d?.model||'',serial:d?.serial||'',node:'',package:'',enabled:true}
  open.value=true
}
function save(data){
  task(async()=>{await api('put','/mobile/devices',data);open.value=false;await load()})
}
function remove(row){
  task(async()=>{await api('del','/mobile/devices/'+row.id,{query:{revision:row.revision}});await load()},'解除设备绑定？已保存的页面快照会保留。')
}
onMounted(()=>task(load))
</script>
