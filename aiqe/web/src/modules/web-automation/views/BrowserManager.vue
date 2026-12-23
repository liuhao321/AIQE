<template>
  <main class="web-tool">
    <header><div><h1>浏览器管理</h1><p>配置 WEB 自动化使用的浏览器和执行位置。</p></div><el-button type="primary" @click="save">保存配置</el-button></header>
    <el-card shadow="never">
      <el-form label-position="top" class="form">
        <el-form-item label="执行位置"><el-radio-group v-model="form.mode"><el-radio-button label="local">本地浏览器</el-radio-button><el-radio-button label="remote">远程浏览器</el-radio-button></el-radio-group></el-form-item>
        <el-form-item label="浏览器"><el-select v-model="form.browser"><el-option label="Chromium" value="chromium"/><el-option label="Chrome" value="chrome"/><el-option label="Edge" value="msedge"/></el-select></el-form-item>
        <el-form-item label="运行模式"><el-radio-group v-model="form.headless"><el-radio-button :label="false">有头模式</el-radio-button><el-radio-button :label="true">无头模式</el-radio-button></el-radio-group></el-form-item>
        <el-form-item v-if="form.mode==='remote'" label="远程连接地址"><el-input v-model="form.endpoint" placeholder="例如 ws://127.0.0.1:9222 或 Selenium Grid 地址"/></el-form-item>
        <el-form-item label="窗口尺寸"><el-input v-model="form.viewport" placeholder="1440x900"/></el-form-item>
      </el-form>
      <el-alert type="info" :closable="false" title="本地模式使用平台所在机器的浏览器。远程模式需要预先启动浏览器驱动或 Playwright 连接服务。"/>
    </el-card>
  </main>
</template>
<script setup>
import { reactive } from 'vue'
import { ElMessage } from 'element-plus'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'
const project=useCurrentProjectStore()
const key=()=>`aiqe.web.browser.${project.currentProjectId||'default'}`
function read(){try{return JSON.parse(localStorage.getItem(key())||'{}')}catch{return {}}}
const form=reactive({mode:'local',browser:'chromium',headless:false,endpoint:'',viewport:'1440x900',...read()})
function save(){ localStorage.setItem(key(),JSON.stringify(form)); ElMessage.success('浏览器配置已保存') }
</script>
<style scoped>.web-tool{padding:22px;display:flex;flex-direction:column;gap:16px;overflow:auto}header{display:flex;align-items:center;justify-content:space-between;gap:16px}h1,p{margin:0}p{margin-top:6px;color:var(--color-text-2)}.form{max-width:720px}.el-select{width:100%}</style>
