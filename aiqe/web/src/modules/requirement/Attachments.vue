<template>
  <div class="attachments">
    <el-button v-for="file in files" :key="file.id" plain size="small" @click="open(file)">
      <el-icon><Paperclip /></el-icon>{{ file.name }} · {{ image(file) ? '预览' : '下载' }}
    </el-button>
    <el-dialog v-model="visible" :title="name" width="min(850px,92vw)" append-to-body @closed="clear">
      <img v-if="src" :src="src" :alt="name" style="display:block;max-width:100%;max-height:64vh;margin:auto;object-fit:contain" />
      <template #footer><el-button @click="download(blob,name)">下载原图</el-button></template>
    </el-dialog>
  </div>
</template>
<script setup>
import { onBeforeUnmount, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Paperclip } from '@element-plus/icons-vue'
import { reviews, download } from './api'
const props = defineProps({ pid:String, files:Array })
const src=ref(''), visible=ref(false), name=ref('')
let blob, seq=0
const image=f=>/\.(png|jpe?g|webp)$/i.test(f.name)
function clear(){seq++; if(src.value)URL.revokeObjectURL(src.value); src.value='';blob=null}
onBeforeUnmount(clear)
async function open(file){
  clear()
  const turn=seq
  try {
    const content=await reviews(props.pid).blob(file.id)
    if(turn!==seq)return
    if(!image(file) || !content.type.startsWith('image/')) return download(content,file.name)
    blob=content
    name.value=file.name
    src.value=URL.createObjectURL(blob)
    visible.value=true
  }catch(e){ElMessage.error(e.message)}
}
</script>
<style scoped>
.attachments{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.attachments .el-button{margin:0;white-space:normal;overflow-wrap:anywhere;height:auto;max-width:100%}
</style>