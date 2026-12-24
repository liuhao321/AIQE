<template>
  <main class="not-found">
    <section class="not-found-card">
      <div class="code">404</div>
      <h1>页面不存在</h1>
      <p>当前地址没有对应的功能页面，可能是菜单版本或访问地址不一致。</p>
      <div class="actions">
        <el-button @click="goBack">返回上一页</el-button>
        <el-button type="primary" @click="$router.push('/dashboard')">回到仪表盘</el-button>
      </div>
    </section>
  </main>
</template>

<script setup>
function goBack () {
  if (window.history.length > 1) window.history.back()
  else window.location.hash = '#/dashboard'
}
</script>

<style scoped>
.not-found { min-height: 100vh; display:flex; align-items:center; justify-content:center; padding:32px; background:var(--bg-page); }
.not-found-card { width:min(520px,100%); padding:48px 40px; text-align:center; background:var(--bg-surface); border:1px solid var(--color-border); border-radius:var(--radius-lg); box-shadow:var(--shadow-lg); }
.code { color:var(--color-primary); font:700 64px/1 var(--font-mono); letter-spacing:4px; }
h1 { margin:18px 0 10px; color:var(--color-text); font-size:24px; }
p { margin:0 auto 28px; color:var(--color-text-3); line-height:1.7; }
.actions { display:flex; justify-content:center; gap:12px; }
</style>
