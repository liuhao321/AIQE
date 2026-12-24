<template><el-button size="small" :disabled="disabled" @click="pick">技能</el-button></template>
<script setup>
const props=defineProps({modelValue:String,disabled:Boolean}); const emit=defineEmits(['update:modelValue','open','picked']);
function pick(){emit('open'); emit('update:modelValue',(props.modelValue||'') + '/'); emit('picked')}
</script>
