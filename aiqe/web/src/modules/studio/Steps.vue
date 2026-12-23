<template>
  <div class="steps">
    <div class="bar">
      <strong>执行顺序 · {{ rows.length }} 步</strong>
      <el-button v-if="!web && channel!=='app'" text @click="sample">添加离线示例</el-button>
      <el-button v-if="!web && channel!=='app'" text @click="file.click()">从 OpenAPI 选择</el-button>
      <input type="file" ref="file" hidden accept=".json" @change="loadSpec" />
    </div>
    <div v-if="operations.length" class="bar">
      <el-select filterable v-model="pick" placeholder="选择接口">
        <el-option
          v-for="(x, i) in operations"
          :key="i"
          :label="x.method + ' ' + x.target + ' · ' + x.name"
          :value="i"
        />
      </el-select>
      <el-button @click="insert">添加接口</el-button>
    </div>
    <p v-if="web">可选择共享元素或输入定位器。输入值可引用普通环境变量，格式为 <code v-pre>{{INPUT_NAME}}</code>。</p>
    <p v-else v-pre>
      通过 {{ 变量名 }} 引用数据列、环境普通变量或提取结果。断言使用 JSON 值，字段路径如
      items.0.name。请勿填写密钥。
    </p>
    <section v-for="(s, i) in rows" :key="i">
      <div class="bar">
        <b>{{ i + 1 }}</b>
        <el-select v-model="s.action" style="width: 136px" @change="reset(i, s.action)">
          <el-option
            v-for="(l, k) in available"
            :key="k"
            :value="k"
            :label="l"
            :disabled="k === 'include' && fragment"
          />
        </el-select>
        <template v-if="s.action === 'http'">
          <el-select v-model="s.method" style="width: 112px"
            ><el-option
              v-for="m in ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']"
              :key="m"
              :value="m"
          /></el-select>
          <span>期望</span
          ><el-input-number
            v-model="s.status"
            :min="100"
            :max="599"
            controls-position="right"
            style="width: 90px"
          />
        </template>
        <el-select v-if="s.action === 'assert'" v-model="s.op" style="width: 105px">
          <el-option
            v-for="(v, k) in { eq: '等于', contains: '包含', exists: '存在', count: '长度' }"
            :key="k"
            :value="k"
            :label="v"
          />
        </el-select>
        <span style="flex: 1"></span>
        <el-button link :disabled="i === 0" @click="move(i, -1)">上移</el-button>
        <el-button link :disabled="i === rows.length - 1" @click="move(i, 1)">下移</el-button>
        <el-button link @click="rows.splice(i + 1, 0, { ...s })">复制</el-button>
        <el-button link type="danger" @click="rows.splice(i, 1)">移除</el-button>
      </div>
      <el-select
        v-if="selection[s.action]"
        v-model="s.target"
        filterable
        :clearable="s.action === 'mock'"
        value-on-clear=""
        :placeholder="s.action === 'mock' ? '可选已保存响应，或在下方填写 JSON' : '选择已保存的资产'"
      >
        <el-option
          v-for="x in lib[selection[s.action]]"
          :key="x.id"
          :label="x.name"
          :value="(s.action === 'mock' ? '@' : '') + x.id"
        />
      </el-select>
      <el-select
        v-else-if="ui.includes(s.action)"
        v-model="s.target"
        filterable
        allow-create
        default-first-option
        placeholder="选择页面元素或输入 CSS、text=文字后按回车"
      >
        <el-option v-for="x in lib.element" :key="x.id" :value="'@' + x.id" :label="x.name + ' · ' + x.selector" />
      </el-select>
      <el-input
        v-else
        v-model="s.target"
        :placeholder="['open', 'http'].includes(s.action) ? '站点内路径，如 /cars' : '字段路径，留空表示整个结果'"
      />
      <el-input v-if="s.action === 'extract'" v-model="s.saveAs" placeholder="保存到变量，如 vehicleId" />
      <el-input
        v-if="
          s.action === 'http' || (s.action === 'mock' && !s.target) || (s.action === 'assert' && s.op !== 'exists')
        "
        v-model="s.valueText"
        type="textarea"
        :autosize="{ minRows: 1, maxRows: 8 }"
        :placeholder="s.action === 'http' ? 'JSON 对象，支持 params、headers、json' : 'JSON 值'"
      />
      <el-input
        v-if="['type', 'fill', 'select', 'appText', 'text'].includes(s.action)"
        v-model="s.valueText"
        placeholder="输入内容或期望文本"
      />
    </section>
    <div class="bar">
      <el-button
        v-for="k in web || channel ? Object.keys(available).filter(k=>!fragment || k!=='include') : ['http', 'open', 'click', 'assert', 'tap', 'mock']"
        :key="k"
        @click="rows.push(empty(k))"
        >＋ {{ labels[k] }}</el-button
      >
    </div>
    <p v-if="!web && channel!=='api'">APP 元素可用资源 ID 或 ~无障碍名称。</p>
    <p v-if="!web && channel!=='app'">数据库查询只断言当前页结果。</p>
  </div>
</template>
<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { labels, ui, fromOpenApi, toEditor } from './steps'
const props=defineProps({ lib: Object, fragment: Boolean, web:Boolean, channel:String })
const available=computed(()=>{
  if(props.web)return webLabels
  const keys={app:['tap','type','appText','include'],api:['http','extract','assert','mock','query','include']}[props.channel]
  return keys?Object.fromEntries(keys.map(k=>[k,labels[k]])):labels
})
const webLabels=Object.fromEntries(['open','click','fill','select','check','visible','text','include'].map(k=>[k,labels[k]]))
const rows = defineModel({ required: true })
const file = ref(null),
  operations = ref([]),
  pick = ref(0)
const selection = { include: 'fragment', query: 'favorite', mock: 'mock' }
const empty = (k) => ({
  action: k,
  target: k === 'open' ? '/' : '',
  method: 'GET',
  status: 200,
  op: 'eq',
  saveAs: '',
  valueText: ['http', 'mock'].includes(k) ? '{}' : '',
})
function reset(i, k) {
  rows.value[i] = empty(k)
}
function move(i, d) {
  rows.value.splice(i + d, 0, rows.value.splice(i, 1)[0])
}
function sample() {
  rows.value.push(
    ...toEditor([
      { action: 'mock', target: '', value: { items: [{ id: 1 }] } },
      { action: 'assert', target: 'items', op: 'count', value: 1 },
    ]),
  )
}
async function loadSpec() {
  try {
    const f = file.value.files[0]
    if (!f) return
    if (f.size > 5e6) throw Error('文件超过 5 MB')
    operations.value = fromOpenApi(JSON.parse(await f.text()))
    pick.value = 0
    if (!operations.value.length) throw Error('未找到可导入接口')
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    file.value.value = ''
  }
}
function insert() {
  const { name, ...step } = operations.value[pick.value]
  rows.value.push(...toEditor([step]))
}
</script>
<style scoped>
.bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.bar .el-button + .el-button {
  margin-left: 0;
}
section {
  display: grid;
  gap: 8px;
  background: var(--el-fill-color-lighter);
  border: 1px solid var(--el-border-color-light);
  padding: 12px;
  margin: 10px 0;
  border-radius: 8px;
}
p {
  color: var(--el-text-color-secondary);
  line-height: 1.7;
  font-size: 13px;
}
</style>
