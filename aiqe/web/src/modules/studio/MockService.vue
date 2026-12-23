<template>
  <main class="project-desk">
    <header class="toolbar">
      <h1>Mock 服务</h1><span class="muted grow">{{project.currentName}}</span>
      <el-button @click="$router.push('/studio/mock')">离线模拟响应</el-button>
      <el-button :loading="busy" @click="task(load)">刷新</el-button>
      <el-button v-if="project.canWrite" type="primary" @click="edit()">新建规则</el-button>
    </header>
    <el-alert v-if="error" type="error" :title="error" :closable="false"/>
    <el-empty v-if="!project.canWrite" description="请联系项目管理员开通写入权限后管理 Mock 服务"/>
    <template v-else>
      <section class="sheet">
        <div class="toolbar">
          <el-tag :type="info.active?'success':'info'">{{info.active?'已开启':'已关闭'}}</el-tag>
          <code class="grow">{{base}}</code>
          <el-button @click="copy(base)">复制地址</el-button>
          <template v-if="project.canManage">
            <el-button @click="issue">{{info.active?'重置密钥':'开启服务'}}</el-button>
            <el-button v-if="info.active" type="danger" plain @click="revoke">关闭服务</el-button>
          </template>
        </div>
        <span class="muted">调用时在地址后拼接规则路径，请求头携带 X-Mock-Key。优先级数字越大越先匹配。关闭服务仍可预览。</span>
      </section>
      <section class="sheet" style="margin-top:16px">
        <el-tabs v-model="tab">
          <el-tab-pane :label="'接口规则 · '+info.rules.length" name="rules">
            <div class="toolbar">
              <el-input v-model="search" clearable placeholder="搜索名称、路径或方法" style="max-width:310px"/>
              <el-button @click="test()">测试匹配</el-button>
            </div>
            <el-table :data="filtered" empty-text="暂无匹配规则">
              <el-table-column label="接口" min-width="215"><template #default="{row}">
                <b>{{row.name}}</b><div><code>{{row.method}} {{row.path}}</code></div>
              </template></el-table-column>
              <el-table-column label="优先级" prop="priority" width="86"/>
              <el-table-column label="响应" min-width="130"><template #default="{row}">{{row.status}} · {{row.delay}} ms</template></el-table-column>
              <el-table-column label="启用" width="76"><template #default="{row}">
                <el-switch :model-value="row.enabled" :disabled="busy" @change="enable(row)"/>
              </template></el-table-column>
              <el-table-column label="操作" min-width="245"><template #default="{row}">
                <el-button link type="primary" @click="test(row)">预览</el-button>
                <el-button link @click="edit(row)">编辑</el-button>
                <el-button link @click="edit(row,true)">复制</el-button>
                <el-button link @click="copy(base+row.path)">复制 URL</el-button>
                <el-button link type="danger" @click="remove(row)">删除</el-button>
              </template></el-table-column>
            </el-table>
          </el-tab-pane>
          <el-tab-pane label="调用记录" name="logs">
            <p class="muted">最近 100 次已鉴权调用，仅保存匹配结果和路径模板。预览不会写入记录。</p>
            <el-table :data="info.logs" empty-text="暂无外部调用">
              <el-table-column label="时间" min-width="170"><template #default="{row}">{{new Date(row.revision).toLocaleString()}}</template></el-table-column>
              <el-table-column prop="name" label="规则"/><el-table-column prop="method" label="方法"/>
              <el-table-column prop="path" label="路径模板"/><el-table-column prop="status" label="状态码"/>
              <el-table-column prop="delay" label="延迟 (ms)"/>
            </el-table>
          </el-tab-pane>
        </el-tabs>
      </section>
    </template>
    <el-dialog v-model="keyOpen" title="项目 Mock 密钥" width="min(510px,95vw)" append-to-body @closed="secret=''">
      <p>仅显示一次，请安全保存。请勿将密钥写入 URL 或规则内容。</p>
      <el-input readonly :model-value="secret"/>
      <template #footer><el-button @click="copy(secret)">复制密钥</el-button><el-button type="primary" @click="keyOpen=false">完成</el-button></template>
    </el-dialog>
    <el-drawer v-model="open" append-to-body :title="preview?'测试匹配':form.id?'编辑规则':'新建规则'" size="min(660px,96vw)" destroy-on-close>
      <el-form label-position="top">
        <el-form-item v-if="!preview" label="规则名称" required><el-input v-model.trim="form.name" maxlength="80"/></el-form-item>
        <div class="pair">
          <el-form-item label="方法"><el-select v-model="form.method"><el-option v-for="m in methods" :key="m" :value="m"/></el-select></el-form-item>
          <el-form-item :label="preview?'实际请求路径':'路径模板'" required><el-input v-model.trim="form.path" placeholder="/orders/:id"/></el-form-item>
        </div>
        <div v-if="!preview" class="pair">
          <el-form-item label="优先级"><el-input-number v-model="form.priority" :min="0" :max="999"/></el-form-item>
          <el-form-item label="启用"><el-switch v-model="form.enabled"/></el-form-item>
        </div>
        <p>{{preview?'输入测试请求，按已保存规则预览，不发送真实请求。':'条件留空表示不限，多个条件必须同时满足。参数和请求头的值使用字符串。'}}</p>
        <el-form-item v-for="(label,k) in labels" :key="k" :label="label">
          <el-input v-model="json[k]" type="textarea" :autosize="{minRows:2,maxRows:8}" placeholder="{}"/>
        </el-form-item>
        <template v-if="!preview">
          <div class="pair">
            <el-form-item label="响应状态码"><el-input-number v-model="form.status" :min="200" :max="599"/></el-form-item>
            <el-form-item label="延迟 (ms)"><el-input-number v-model="form.delay" :min="0" :max="10000"/></el-form-item>
          </div>
          <el-form-item label="响应头（JSON）"><el-input v-model="json.responseHeaders" placeholder="支持 ETag、Retry-After、X-Mock-Result-*"/></el-form-item>
          <el-form-item label="响应正文（JSON）"><el-input v-model="json.response" type="textarea" :rows="7"/></el-form-item>
          <small v-pre>动态值可使用 "{{path.id}}"、"{{query.name}}" 或 "{{body.name}}"。只使用模拟数据。</small>
        </template>
        <pre v-else-if="result">{{pretty(result)}}</pre>
        <el-alert v-if="error" :title="error" type="error" :closable="false"/>
      </el-form>
      <template #footer><el-button @click="open=false">关闭</el-button><el-button type="primary" :loading="busy" @click="submit">{{preview?'预览结果':'保存规则'}}</el-button></template>
    </el-drawer>
  </main>
</template>
<script setup>
import {computed,ref,onMounted} from 'vue'
import {ElMessage} from 'element-plus'
import {useDesk} from './projectDesk'
import {API_BASE} from '../../config'
const {project,api,busy,error,pid,task}=useDesk()
const base=location.origin+API_BASE+'/mock/'+pid, methods=['GET','POST','PUT','PATCH','DELETE']
const labels={query:'查询参数（JSON）',headers:'请求头（JSON）',body:'请求正文（JSON）'}
const pretty=x=>JSON.stringify(x,null,2)
const info=ref({rules:[],logs:[],active:false}),secret=ref(''),keyOpen=ref(false),tab=ref('rules'),search=ref('')
const open=ref(false),form=ref({}),preview=ref(false),json=ref({}),result=ref()
const filtered=computed(()=>info.value.rules.filter(r=>[r.name,r.method,r.path].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())))
async function load(){if(project.canWrite)info.value=await api('get','/mocks')}
function issue(){
  task(async()=>{
    secret.value=await api('post','/mocks/key')
    keyOpen.value=true
    await load()
  },info.value.active?'旧密钥将立即失效，确认重新生成？':'开启后，持有密钥的调用方可访问本项目的所有启用规则。')
}
function revoke(){task(async()=>{await api('del','/mocks/key');await load()},'关闭后所有外部调用立即失效，规则保留。')}
async function copy(text){
  try{await navigator.clipboard.writeText(text);ElMessage.success('已复制')}
  catch{ElMessage.warning('浏览器未允许复制，请手动选择文本')}
}
function edit(row,duplicate=false){
  error.value='';result.value=null;preview.value=false
  form.value=row?{...row}:{method:'GET',path:'/orders/:id',name:'',priority:50,enabled:true,status:200,delay:0,response:{id:'{{path.id}}',status:'ok'}}
  if(duplicate){delete form.value.id;delete form.value.revision;form.value.name+=' 副本';form.value.enabled=false}
  json.value={}
  for(const k of [...Object.keys(labels),'responseHeaders','response']){
    const v=form.value[k]
    json.value[k]=k==='response'?pretty(v):v&&Object.keys(v).length?pretty(v):''
  }
  open.value=true
}
function test(row){
  edit(row);preview.value=true
  form.value.path=form.value.path.replace(/:[a-zA-Z_]\w*/g,'123')
  if(row)submit()
}
function submit(){
  task(async()=>{
    result.value=null
    const {method,path}=form.value
    const body=preview.value?{method,path}:{...form.value}
    if(!path?.startsWith('/')||path.includes('?'))throw Error('路径以 / 开头，查询参数请单独填写')
    for(const key of Object.keys(json.value)){
      if(preview.value&&!(key in labels))continue
      try{body[key]=JSON.parse(json.value[key]?.trim()||'{}')}
      catch{throw Error((labels[key]||'响应')+' 格式错误')}
    }
    if(preview.value){result.value=await api('post','/mocks/preview',body);return}
    await api('put','/mocks',body);open.value=false;tab.value='rules';await load()
  })
}
function enable(row){task(async()=>{await api('put','/mocks',{...row,enabled:!row.enabled});await load()})}
function remove(row){task(async()=>{await api('del','/mocks/rules/'+row.id,{query:{revision:row.revision}});await load()},'确认删除规则「'+row.name+'」？')}
onMounted(()=>task(load))
</script>
<style scoped>
.pair{display:grid;grid-template-columns:minmax(130px,1fr) 2fr;gap:16px}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;background:var(--el-fill-color-light)}
</style>
