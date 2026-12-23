<template>
  <section v-if="data" class="panel board">
    <strong>场景与手工轮次</strong>
    <router-link to="/studio/scenarios">执行场景 {{ data.scenarios }}</router-link>
    <router-link to="/studio/runs"
      >最近 {{ data.total }} 轮 · 通过 {{ data.passed }} · 未通过 {{ data.failed }}</router-link
    >
    <router-link v-if="data.last" :to="{ path: '/studio/runs', query: { id: data.last.id } }"
      >最近执行 · {{ data.last.title }} →</router-link
    >
  </section>
</template>
<script setup>
import { watch, ref } from 'vue'
import { http } from '../../api/http'
const props = defineProps({ pid: String, loading: Boolean })
const data = ref(null)
watch(
  () => props.loading,
  async (v) => {
    if (v || !props.pid) return
    try {
      const r = await http.get('/studio/' + props.pid + '/summary')
      if (r.ok) data.value = r.data
    } catch {
      data.value = null
    }
  },
  { immediate: true },
)
</script>
<style scoped>
.board {
  display: flex;
  gap: 18px;
  align-items: center;
  flex-wrap: wrap;
  padding: 14px 18px;
  font-size: 13px;
}
a {
  color: var(--el-color-primary);
  text-decoration: none;
}
a:hover {
  text-decoration: underline;
}
</style>
