<template>
  <div class="auth-page">
    <!-- 浮动光斑 -->
    <div class="floating-orb orb-1"></div>
    <div class="floating-orb orb-2"></div>
    <div class="floating-orb orb-3"></div>

    <!-- 左侧品牌区 -->
    <aside class="auth-brand">
      <div class="brand-logo">
        <div class="logo-icon">A</div>
        <span>AIQE 测试管理平台</span>
      </div>
      <div class="brand-slogan">
        <slot name="slogan">统一管理 · 智能编排<br />高效执行测试</slot>
      </div>
      <div class="brand-desc">
        <slot name="desc">面向测试工程师的一体化工作台：测试点、接口文档、用例编排、测试计划、报告生成全流程在线。</slot>
      </div>
      <div class="brand-features">
        <slot name="features">
          <div class="brand-feature">测试资源统一管理</div>
          <div class="brand-feature">用例在线编写调试</div>
          <div class="brand-feature">可视化测试计划</div>
          <div class="brand-feature">多维度报告输出</div>
        </slot>
      </div>
      <div class="brand-footer"><span class="status-dot"></span>© 2026 AIQE Platform · v1.0.0-demo</div>
    </aside>

    <!-- 右侧路由出口 -->
    <main class="auth-form-wrap">
      <router-view />
    </main>
  </div>
</template>

<script setup>
</script>

<style scoped>
.auth-page {
  min-height: 100vh;
  display: flex;
  position: relative;
  overflow: hidden;
}

.auth-page::before {
  content: '';
  position: fixed; inset: 0;
  background:
    radial-gradient(ellipse 60% 50% at 15% 20%, rgba(0, 212, 255, 0.25), transparent 50%),
    radial-gradient(ellipse 50% 60% at 85% 80%, rgba(168, 85, 247, 0.20), transparent 50%),
    radial-gradient(ellipse 40% 40% at 50% 50%, rgba(16, 185, 129, 0.08), transparent 60%);
  z-index: -2;
  animation: aurora 15s ease-in-out infinite alternate;
}
.auth-page::after {
  content: '';
  position: fixed; inset: 0;
  background-image:
    linear-gradient(rgba(0, 212, 255, 0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(0, 212, 255, 0.06) 1px, transparent 1px);
  background-size: 48px 48px;
  z-index: -1;
  mask-image: radial-gradient(ellipse 70% 70% at center, black 30%, transparent 80%);
  -webkit-mask-image: radial-gradient(ellipse 70% 70% at center, black 30%, transparent 80%);
  animation: grid-move 20s linear infinite;
}
@keyframes aurora { 0% { transform: translate(0, 0) scale(1); } 50% { transform: translate(20px, -20px) scale(1.1); } 100% { transform: translate(-20px, 20px) scale(1); } }
@keyframes grid-move { from { background-position: 0 0; } to { background-position: 48px 48px; } }

.auth-brand {
  flex: 1.2;
  color: var(--color-text);
  display: flex; flex-direction: column; justify-content: center;
  padding: 0 64px;
  position: relative; overflow: hidden;
  border-right: 1px solid var(--color-border);
}
/* 深色渐变背景仅在深色主题下生效，浅色主题保持透明 */
html[data-theme="dark"] .auth-brand {
  background: linear-gradient(135deg, rgba(2, 6, 23, 0.6), rgba(10, 14, 39, 0.4));
}
.auth-brand::before {
  content: ""; position: absolute; inset: 0;
  background-image:
    linear-gradient(rgba(0, 212, 255, 0.08) 1px, transparent 1px),
    linear-gradient(90deg, rgba(0, 212, 255, 0.08) 1px, transparent 1px);
  background-size: 32px 32px;
  mask-image: linear-gradient(135deg, black, transparent 80%);
  -webkit-mask-image: linear-gradient(135deg, black, transparent 80%);
  pointer-events: none;
}
.auth-brand > * { position: relative; z-index: 1; }

.brand-logo {
  display: flex; align-items: center; gap: 14px;
  font-size: 22px; font-weight: 600;
  margin-bottom: 32px;
}
.brand-logo .logo-icon {
  width: 52px; height: 52px;
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary));
  border-radius: var(--radius);
  display: flex; align-items: center; justify-content: center;
  font-size: 26px; font-weight: 700; color: #02131e;
  box-shadow: 0 0 24px var(--glow-primary), inset 0 0 12px rgba(255,255,255,0.2);
  position: relative;
}
.brand-logo .logo-icon::before {
  content: '';
  position: absolute; inset: -3px;
  background: linear-gradient(135deg, var(--color-primary), var(--color-secondary), var(--color-accent));
  border-radius: var(--radius);
  filter: blur(12px); opacity: 0.5; z-index: -1;
}
.brand-slogan {
  font-size: 36px; font-weight: 700; margin-bottom: 16px; line-height: 1.3;
  background: linear-gradient(135deg, #fff, var(--color-primary) 60%, var(--color-secondary));
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  letter-spacing: 1px;
}
.brand-desc {
  font-size: 14px; color: var(--color-text-3); line-height: 1.8; max-width: 460px;
  margin-bottom: 36px;
}
.brand-features {
  display: grid; grid-template-columns: 1fr 1fr; gap: 14px;
  max-width: 500px;
}
.brand-feature {
  display: flex; align-items: center; gap: 10px;
  font-size: 13px; color: var(--color-text-2);
  padding: 10px 14px;
  background: rgba(0, 212, 255, 0.05);
  border: 1px solid var(--color-border);
  border-radius: var(--radius);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  transition: var(--transition);
}
.brand-feature:hover {
  border-color: var(--color-border-glow);
  background: rgba(0, 212, 255, 0.1);
  transform: translateX(4px);
}
.brand-feature::before {
  content: "›";
  display: inline-flex; align-items: center; justify-content: center;
  width: 18px; height: 18px; border-radius: 4px;
  background: linear-gradient(135deg, var(--color-primary), var(--color-primary-2));
  color: #02131e; font-weight: 700; font-size: 14px;
  flex-shrink: 0;
  box-shadow: 0 0 8px var(--glow-primary);
}
.brand-footer {
  position: absolute; bottom: 24px; left: 64px;
  font-size: 12px; color: var(--color-text-4);
  font-family: var(--font-mono);
  display: flex; align-items: center; gap: 8px;
}

.auth-form-wrap {
  flex: 1;
  display: flex; align-items: center; justify-content: center;
  padding: 32px;
  position: relative;
}

/* ===== 浅色主题适配 ===== */
/* 注意：不能写 :global(html[...]) .foo —— Vue scoped 编译会丢弃 :global() 之后的兄弟部分，
   导致规则错误地作用于 html 元素本身。直接写后代选择器即可（仅最后一个复合选择器会被加 data-v）。 */
html[data-theme="light"] .auth-page::before {
  background:
    radial-gradient(ellipse 60% 50% at 15% 20%, rgba(0, 145, 200, 0.18), transparent 50%),
    radial-gradient(ellipse 50% 60% at 85% 80%, rgba(140, 70, 220, 0.14), transparent 50%),
    radial-gradient(ellipse 40% 40% at 50% 50%, rgba(16, 185, 129, 0.06), transparent 60%);
}
html[data-theme="light"] .auth-page::after {
  background-image:
    linear-gradient(rgba(15, 30, 60, 0.06) 1px, transparent 1px),
    linear-gradient(90deg, rgba(15, 30, 60, 0.06) 1px, transparent 1px);
}
html[data-theme="light"] .auth-brand {
  background: transparent;
  color: #1a2233;
  border-right: 1px solid rgba(15, 30, 60, 0.08);
}
html[data-theme="light"] .auth-brand::before {
  background-image:
    linear-gradient(rgba(15, 30, 60, 0.05) 1px, transparent 1px),
    linear-gradient(90deg, rgba(15, 30, 60, 0.05) 1px, transparent 1px);
}
html[data-theme="light"] body .brand-slogan {
  /* 浅色主题全局规则会强制 -webkit-text-fill-color:#000 !important，
     导致渐变文字失效变成色块，这里直接用纯色文字并同时覆盖两个属性 */
  background: none !important;
  color: #1a2233 !important;
  -webkit-text-fill-color: #1a2233 !important;
}
html[data-theme="light"] body .brand-desc {
  color: #45526b !important;
  -webkit-text-fill-color: #45526b !important;
}
html[data-theme="light"] .brand-feature {
  background: rgba(0, 145, 200, 0.05) !important;
  border-color: rgba(15, 30, 60, 0.08) !important;
}
html[data-theme="light"] body .brand-feature {
  color: #45526b !important;
  -webkit-text-fill-color: #45526b !important;
}
html[data-theme="light"] .brand-feature:hover {
  background: rgba(0, 145, 200, 0.10) !important;
  border-color: rgba(0, 145, 200, 0.4) !important;
}
html[data-theme="light"] body .brand-feature:hover {
  color: #0076a6 !important;
  -webkit-text-fill-color: #0076a6 !important;
}
html[data-theme="light"] body .brand-footer {
  color: #7a8597 !important;
  -webkit-text-fill-color: #7a8597 !important;
}

@media (max-width: 900px) {
  .auth-brand { display: none; }
  .auth-page { justify-content: center; }
}
</style>
