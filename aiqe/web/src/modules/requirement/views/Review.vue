<template>
  <main class="review-page">
    <header>
      <div class="grow">
        <h1>需求评审 <small>{{ project.currentName }}</small></h1>
        <p>选择需求后点击「AI 需求评审」，评审结果保存回需求。可随时在需求原文里编辑并保存需求，再重新评审。</p>
      </div>
      <el-button :icon="Refresh" :disabled="busy" @click="load">刷新</el-button>
    </header>
    <el-alert v-if="error" :title="error" type="error" @close="error=''" />
    <div class="columns" v-loading="loading">
      <section class="panel list">
        <div class="search">
          <el-input clearable :disabled="busy" v-model="query" :prefix-icon="Search" placeholder="搜索标题或描述"/>
          <el-select v-model="filter" :disabled="busy" aria-label="评审状态"><el-option v-for="v in filters" :key="v" :value="v"/></el-select>
        </div>
        <p class="count">共 {{ rows.length }} 条</p>
        <el-empty v-if="!rows.length" :image-size="64" :description="items.length?'没有匹配的需求':'需求列表还没有需求，请先在需求列表新建或导入'"/>
        <div v-for="row in rows" :key="row.id" class="entry" :class="{active:active?.id===row.id}" @click="focus=row.id">
          <span><b>{{ row.priority }}</b> · {{ live?.id===row.id ? '评审中' : status(row) }}<small v-if="imageTotal(row)"> · 原型图 {{ imageTotal(row) }}</small></span>
          <strong>{{ row.title }}</strong>
        </div>
      </section>
      <section class="panel source" v-if="active">
        <div class="col-head">
          <b>需求原文</b>
          <div class="grow"></div>
          <el-button type="primary" size="small" :icon="MagicStick" :loading="action==='review'" :disabled="busy || chat.loadingModels" @click="run()">AI 需求评审</el-button>
          <el-button v-if="!editing" size="small" :icon="Edit" :disabled="busy" @click="startEdit">编辑需求</el-button>
        </div>
        <template v-if="!editing">
          <h2>{{ active.title }}</h2>
          <div class="meta"><span>{{ active.priority }}</span><span>更新于 {{ time(active.updatedAt) }}</span></div>
          <template v-if="imageTotal(active)">
            <div class="file-heading"><b>原型图 · {{ imageTotal(active) }} 张</b><el-tag size="small" effect="plain">随评审发送</el-tag></div>
            <Attachments :key="active.id+'images'" :pid="pid" :files="active.files.filter(f=>f.prototype)"/>
          </template>
          <h3>需求描述</h3>
          <div class="prose">{{ active.description || '尚未填写描述' }}</div>
          <h3>验收标准</h3>
          <div class="prose">{{ active.acceptance || '尚未填写验收标准' }}</div>
        </template>
        <template v-else>
          <el-form label-position="top" @submit.prevent>
            <el-form-item label="需求标题" required><el-input v-model="form.title" maxlength="160" /></el-form-item>
            <div class="pair">
              <el-form-item label="优先级">
                <el-select v-model="form.priority"><el-option v-for="p in ['P0','P1','P2','P3']" :key="p" :value="p" :label="p" /></el-select>
              </el-form-item>
              <el-form-item label="所属需求目录">
                <el-cascader v-model="form.nodeId" style="width:100%" :options="cascaderOptions" :show-all-levels="true" filterable clearable
                  :props="cascadeProps" placeholder="选择 菜单 / 模块 / 功能（可留空）" />
              </el-form-item>
            </div>
            <el-form-item label="需求描述" required><el-input v-model="form.description" type="textarea" :rows="5" maxlength="30000" /></el-form-item>
            <el-form-item label="验收标准"><el-input v-model="form.acceptance" type="textarea" :rows="4" maxlength="16000" /></el-form-item>
          </el-form>
          <el-alert v-if="formError" type="error" :title="formError" :closable="false"/>
          <div class="actions">
            <el-button size="small" :disabled="saving" @click="editing=false">取消</el-button>
            <el-button size="small" type="primary" :loading="saving" :disabled="!form.title.trim() || !form.description.trim()" @click="save">保存需求</el-button>
          </div>
        </template>
      </section>
      <section class="panel review" v-if="active">
        <div class="col-head">
          <b>评审意见</b>
          <div class="grow"></div>
          <el-tag v-if="liveHere" type="primary" effect="plain" size="small">评审中</el-tag>
          <el-tag v-else :type="status(active)==='已评审'?'success':'warning'" effect="plain" size="small">{{ status(active) }}</el-tag>
        </div>
        <div v-if="liveHere" class="live" role="status">
          <el-icon class="is-loading"><Loading /></el-icon>
          <strong>{{ live.message }}</strong>
          <span>{{ elapsed }} 秒</span>
        </div>
        <div v-if="issuesById[active.id]" class="problem">
          <strong>{{ issuesById[active.id] }}</strong>
          <p>{{ active.review ? '已保留上次评审结果。' : '需求未被修改。' }}可再次点击「AI 需求评审」重试。</p>
        </div>
        <p v-if="!report && !liveHere && !issuesById[active.id]" class="hint">点击上方「AI 需求评审」生成评审意见。</p>
        <template v-if="report">
          <p v-if="liveReview" class="hint">正在生成预览，完整校验后保存。</p>
          <p class="stale" v-if="!liveReview && !fresh(active)">需求已更新，以下为上一次评审意见。请重新评审。</p>
          <div class="review-top">
            <el-tag v-if="report.verdict" :type="report.verdict==='通过'?'success':'warning'">{{ report.verdict }}</el-tag>
            <span v-if="!liveReview && active.review">{{ active.review.model }} · {{ time(active.review.at) }} · {{ active.review.by }} · {{ active.review.images ? '已发送 '+active.review.images+' 张原型图' : '仅文本' }}</span>
          </div>
          <div class="prose">{{ report.summary }}</div>
          <div class="issue" v-for="(issue,i) in report.issues" :key="i">
            <el-tag v-if="issue.severity" size="small" :type="issue.severity==='阻塞'?'danger':issue.severity==='重要'?'warning':'info'">{{ issue.severity }}</el-tag>
            <b> {{ issue.area }}</b>
            <p v-if="issue.evidence">原文依据 · {{ issue.evidence }}</p>
            <div>{{ issue.question }}</div>
            <div v-if="issue.suggestion" class="advice">建议 · {{ issue.suggestion }}</div>
          </div>
          <h3 v-if="report.acceptance?.length">验收示例</h3>
          <ol><li v-for="(line,i) in report.acceptance" :key="i">{{ line }}</li></ol>
        </template>
      </section>
      <section v-else class="panel empty">
        <el-icon :size="32"><DocumentChecked/></el-icon>
        <h3>需求与评审意见</h3>
        <p>在左侧选择需求，查看需求原文和评审结果。</p>
      </section>
    </div>
  </main>
</template>
<script setup>
import { computed, ref, onMounted, onBeforeUnmount } from 'vue'
import { useRoute } from 'vue-router'
import { Loading, Refresh, MagicStick, Edit, Search, DocumentChecked } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useCurrentProjectStore } from '../../../stores/currentProject'
import { useChatStore } from '../../../stores/chat'
import { reviews } from '../api'
import { requirementApi } from '../../../api/requirement.js'
import Attachments from '../Attachments.vue'

defineOptions({ name: 'RequirementReview' })
const project = useCurrentProjectStore(), chat = useChatStore(), route = useRoute()
// 项目恢复是异步的，不能在 setup 阶段捕获一个尚未存在的 projectId。
// 评审页从需求列表跳转时尤其容易遇到这个竞态，导致页面显示 0 条需求。
const pid = computed(() => project.currentProjectId || '')
const model = computed(()=>chat.currentModel()?.modelCode || chat.currentModel()?.name || '模型中心默认模型')
const items=ref([]), focus=ref(String(route.query.requirement || '')), query=ref(''), filter=ref('全部状态')
const filters=['全部状态','未评审','已评审']
const loading=ref(false), saving=ref(false), editing=ref(false), action=ref(''), error=ref('')
const form=ref({title:'',description:'',acceptance:'',priority:'P1',nodeId:''}), formError=ref('')
const treeNodes=ref([])
const cascadeProps = { value:'value', label:'label', children:'children', checkStrictly:true, emitPath:false }
const cascaderOptions = computed(() => {
  const build = nodes => nodes.map(n => ({ value:n.id, label:n.name, children: n.children?.length ? build(n.children) : undefined }))
  const byId = new Map(treeNodes.value.map(n => [n.id, { id:n.id, parentId:n.parentId || '', name:n.name, children:[] }]))
  const roots = []
  for (const n of byId.values()) { const p = byId.get(n.parentId); if (p) p.children.push(n); else roots.push(n) }
  return build(roots)
})
const imageTotal=row=>(row.files||[]).filter(f=>f.prototype).length
const busy=computed(()=>!!action.value || loading.value || saving.value)
const fresh=r=>r.review?.version===r.version
const status=r=>fresh(r)?'已评审':'未评审'
const time=ms=>new Date(ms).toLocaleString('zh-CN',{hour12:false})
const rows=computed(()=>items.value.filter(r=>(filter.value===filters[0] || status(r)===filter.value) &&
  (r.title+' '+r.description).toLowerCase().includes(query.value.trim().toLowerCase())))
const active=computed(()=>rows.value.find(r=>r.id===focus.value)||rows.value[0])
const live=ref(null), elapsed=ref(0), issuesById=ref({})
const liveHere=computed(()=>!!live.value && live.value.id===active.value?.id)
const liveReview=computed(()=>liveHere.value && action.value==='review')
const report=computed(()=>liveReview.value
  ? (live.value.data ? {issues:[],acceptance:[],...live.value.data} : null)
  : active.value?.review?.result)
let controller, tick
function showUpdate(event){
  if(!live.value)return
  if(event.type==='status')live.value.message=event.message
  if(event.type==='preview'){
    live.value.data=event.data
    live.value.message='正在生成评审意见'
  }
}
let disposed=false
onBeforeUnmount(()=>{disposed=true;clearInterval(tick);controller?.abort()})
async function load(){
  loading.value=true; error.value=''
  try{
    if (!pid.value) await project.restore()
    if (!pid.value) throw new Error('当前没有可用项目，请先选择项目')
    const r = await requirementApi.list(pid.value)
    if(!r.ok) throw new Error(r.message)
    items.value = r.data.items
    issuesById.value={}
  }
  catch(e){error.value=e.message||'加载需求失败'}
  finally{loading.value=false}
}
function startEdit(){
  if(!active.value) return
  const row=active.value
  form.value={title:row.title||'',description:row.description||'',acceptance:row.acceptance||'',priority:row.priority||'P1',nodeId:row.nodeId||''}
  formError.value=''
  editing.value=true
}
async function save(){
  if(saving.value || !active.value)return
  saving.value=true;formError.value=''
  const row=active.value
  try{
    const r=await requirementApi.update(pid.value, row.id, {
      title:form.value.title, description:form.value.description, acceptance:form.value.acceptance,
      priority:form.value.priority, nodeId:form.value.nodeId, files: row.files || [],
      status: row.status || 'draft', version: row.version,
    })
    if(!r.ok) throw new Error(r.message)
    items.value=items.value.map(x=>x.id===row.id?r.data:x)
    editing.value=false
    ElMessage.success('已保存到需求列表')
  }catch(e){formError.value=e.message||'保存失败'}
  finally{saving.value=false}
}
async function run(){
  if(busy.value || !active.value)return
  const row=active.value
  const modelId=chat.modelId || ''
  const images=imageTotal(row)
  try{
    await ElMessageBox.confirm('将对「'+row.title+'」进行 AI 评审，评审结果会保存回需求列表。使用 '+model.value+'。'+(images?'将发送 '+images+' 张原型图。':'仅发送文本。'),'开始 AI 需求评审',
      {confirmButtonText:'开始评审',cancelButtonText:'取消'})
  }catch{return}
  if(disposed)return
  issuesById.value={...issuesById.value,[row.id]:''}
  action.value='review'; focus.value=row.id
  controller=new AbortController()
  const started=Date.now(); elapsed.value=0
  tick=setInterval(()=>{elapsed.value=Math.floor((Date.now()-started)/1000)},1000)
  live.value={id:row.id,message:'正在提交请求',data:null}
  try{
    const updated=await reviews(pid.value).run(row.id,{version:row.version,modelId},showUpdate,controller.signal)
    items.value=items.value.map(r=>r.id===row.id?updated:r)
    ElMessage.success('评审完成，结果已保存回需求')
  }catch(e){
    if(!disposed){
      const message=e instanceof TypeError?'无法连接评审服务，请检查网络后重试':e.message
      issuesById.value={...issuesById.value,[row.id]:message}
    }
  }finally{
    clearInterval(tick)
    live.value=null
    controller=null
    action.value=''
  }
}
async function loadTree(){
  try{ if (!pid.value) await project.restore(); const r = await requirementApi.tree(pid.value); if (r.ok) treeNodes.value = r.data.nodes } catch { treeNodes.value = [] }
}
onMounted(() => { chat.loadModels(); load(); loadTree() })
</script>

<style scoped>
.file-heading{display:flex;align-items:center;gap:9px;flex-wrap:wrap;margin:14px 0 6px;font-size:14px}
.review-page{height:100%;overflow:auto;padding:22px;container-type:inline-size;display:flex;flex-direction:column;gap:16px}
.review-page>*{flex:none}
header{display:flex;align-items:center;flex-wrap:wrap;gap:10px}
.grow{flex:1}
h1,h2,h3,p{margin:0}
h1{font-size:22px}
small,span,p{font-size:13px;font-weight:400}
h1 small{margin-left:7px}
p,.meta span{color:var(--color-text-2);line-height:1.65}
h2{font-size:18px;line-height:1.5;margin:4px 0 6px;color:var(--color-text);overflow-wrap:anywhere}
h3{font-size:15px;margin:16px 0 6px;color:var(--color-text)}
.panel{border:1px solid var(--color-border);background:var(--bg-surface-2);border-radius:14px;min-width:0}
.columns{display:grid;grid-template-columns:220px minmax(300px,0.95fr) minmax(340px,1.1fr);gap:14px;align-items:start}
.list{max-height:74vh;overflow:auto;padding:12px}
.list .search{display:flex;flex-direction:column;gap:8px}
.list .search .el-select{width:100%}
.count{margin:8px 2px;color:var(--color-text-2)}
.entry{display:flex;flex-direction:column;gap:4px;border-top:1px solid var(--color-border);padding:10px;cursor:pointer;color:var(--color-text)}
.entry:hover,.entry.active{background:var(--bg-hover);border-radius:8px}
.entry.active{box-shadow:inset 3px 0 var(--el-color-primary)}
.entry strong{display:block;overflow-wrap:anywhere;line-height:1.55;font-size:14px}
.source,.review{max-height:74vh;overflow:auto;padding:16px 18px;line-height:1.8}
.col-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px;padding-bottom:10px;border-bottom:1px solid var(--color-border)}
.col-head b{font-size:15px;color:var(--color-text)}
.el-button+.el-button{margin-left:0}
.meta{display:flex;gap:10px;flex-wrap:wrap;font-size:13px;color:var(--color-text-2);margin-bottom:8px}
.prose{white-space:pre-wrap;margin:6px 0;font-size:14px;color:var(--color-text);overflow-wrap:anywhere}
.hint{color:var(--color-text-2);font-size:13px}
.live,.problem{background:var(--bg-hover);padding:10px 14px;border-radius:8px;margin:10px 0;overflow-wrap:anywhere}
.live{display:flex;align-items:center;gap:9px;font-size:14px}
.live .el-icon{color:var(--el-color-primary)}
.live span{margin-left:auto;white-space:nowrap;font-variant-numeric:tabular-nums}
.problem{border-left:3px solid var(--el-color-danger)}
.stale{border-left:4px solid var(--el-color-warning);padding-left:10px;margin:8px 0;color:var(--color-text-2)}
.review-top{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:4px 0 8px}
.issue{padding:12px;border:1px solid var(--color-border);border-radius:9px;margin:10px 0;color:var(--color-text)}
.issue p{color:var(--color-text-2)}
.advice{margin-top:6px;padding:6px 10px;background:var(--bg-hover);border-radius:6px}
ol{padding-left:20px;color:var(--color-text)}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.actions{display:flex;justify-content:flex-end;gap:8px;margin-top:8px}
.empty{min-height:320px;text-align:center;display:grid;place-content:center;justify-items:center;gap:10px;padding:20px;grid-column:1 / -1}
.el-button.is-disabled{opacity:.55}
@container (max-width:900px){.columns{grid-template-columns:1fr}.list,.source,.review{max-height:none}}
</style>
