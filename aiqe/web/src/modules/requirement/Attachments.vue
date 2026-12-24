<template><span v-if="files?.length" class="attachments">{{ files.length }} 个附件</span></template>
<script setup>defineProps({pid:String,files:{type:Array,default:()=>[]}})</script>
