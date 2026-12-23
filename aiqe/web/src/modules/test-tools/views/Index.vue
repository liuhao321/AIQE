<template>
  <main class="tools">
    <header>
      <div class="lead"><h1>测试工具 <small>{{ project.currentName }}</small></h1>
        <p>处理测试数据，查看采集进度，管理可复用的动态函数。</p></div>
      <CollectTaskPanel />
      <el-button @click="$router.push('/recordings')">浏览器录制</el-button>
      <el-button @click="$router.push('/function')">动态函数</el-button>
    </header>
    <section>
      <el-tabs v-model="tab" @tab-change="clear">
        <el-tab-pane v-for="(v,k) in types" :key="k" :name="k" :label="v.name"/>
      </el-tabs>
      <p>{{ types[tab].hint }} · 在本机浏览器处理，切换工具将清空输入。</p>
      <div class="buttons">
        <el-button v-for="(label,i) in types[tab].actions" :key="label" :type="i===0?'primary':''" @click="run(i)">{{ label }}</el-button>
        <el-button text @click="clear">清空</el-button>
      </div>
      <el-alert v-if="error" type="error" :title="error" :closable="false"/>
      <div class="grid">
        <div v-if="tab!=='uuid'">
          <h2>输入</h2>
          <el-input v-model="input" type="textarea" :placeholder="types[tab].example" :rows="14" @input="error=output=''"/>
        </div>
        <div>
          <h2>结果 <el-button link type="primary" :disabled="!output" @click="copy">复制结果</el-button></h2>
          <el-input v-model="output" type="textarea" :rows="14" readonly placeholder="转换结果将在此显示"/>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import CollectTaskPanel from '../../chat/components/CollectTaskPanel.vue'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
const project = useCurrentProjectStore()
const types = {
  json:{name:'JSON',actions:['格式化','压缩'],hint:'校验 JSON 语法并转换格式',example:'{"status":"ok","total":2}'},
  url:{name:'URL 编码',actions:['编码','解码'],hint:'适用于单个查询参数',example:'上海 A&B'},
  base64:{name:'Base64',actions:['编码','解码'],hint:'使用 UTF-8 文本编码',example:'测试数据'},
  time:{name:'时间戳',actions:['转换','当前时间'],hint:'输入秒、毫秒时间戳或带时区的日期',example:'1700000000 或 2026-12-16T08:00:00+08:00'},
  uuid:{name:'UUID',actions:['生成一个','生成十个'],hint:'生成随机 UUID v4'}
}
const tab=ref('json'), input=ref(''), output=ref(''), error=ref('')
function clear() { error.value=input.value=output.value='' }
function run(i) {
  output.value=error.value=''
  const s=input.value
  try {
    if (tab.value==='json') output.value=JSON.stringify(JSON.parse(s),null,i ? 0 : 2)
    if (tab.value==='url') output.value=i ? decodeURIComponent(s) : encodeURIComponent(s)
    if (tab.value==='base64') {
      output.value=i ? new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.from(atob(s),c=>c.charCodeAt(0)))
        : btoa(Array.from(new TextEncoder().encode(s),b=>String.fromCharCode(b)).join(''))
    }
    if (tab.value==='uuid') output.value=Array.from({length:i ? 10 : 1},()=>crypto.randomUUID()).join('\n')
    if (tab.value==='time') {
      if (i) input.value=String(Date.now())
      const v=input.value.trim()
      const d=/^-?\d+$/.test(v) ? new Date(Number(v)*(Math.abs(Number(v))<1e11?1000:1)) : new Date(v)
      if (!Number.isFinite(d.getTime())) throw new Error('日期格式无效')
      output.value=['本地时间  '+d.toLocaleString(),'UTC  '+d.toISOString(),'秒  '+Math.floor(d.getTime()/1000),'毫秒  '+d.getTime()].join('\n')
    }
  } catch(e) { error.value='转换失败，请检查输入格式。'+e.message }
}
async function copy() {
  try { await navigator.clipboard.writeText(output.value); ElMessage.success('已复制') }
  catch { ElMessage.warning('当前浏览器不支持自动复制，请选中结果复制') }
}
</script>

<style scoped>
.tools { padding:22px; gap:20px; overflow:auto; container-type:inline-size; }
.tools > * { flex:none; }
header,.buttons,h2 { display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
.lead { margin-right:auto; }
h1 { font-size:22px; }
h2 { font-size:15px; justify-content:space-between; min-height:32px; margin-bottom:6px; }
p,small { font-size:13px; color:var(--color-text-2); line-height:1.8; font-weight:400; }
section { padding:12px 20px 20px; border:1px solid var(--color-border); border-radius:var(--radius-lg); background:var(--bg-surface-2); }
.buttons { margin:18px 0; }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
.grid>div:only-child { grid-column:1/-1; }
:deep(.el-textarea__inner) { font-family:monospace; line-height:1.7; }
:deep(.ct-pop) { bottom:auto; top:100%; left:auto; right:0; z-index:6; }
@container (max-width:720px) { .grid { grid-template-columns:1fr; } :deep(.ct-pop) { left:0; right:auto; } }
</style>
