import { ref, onMounted, onBeforeUnmount } from 'vue'
export function useCompactTable(){ const container=ref(null); const compact=ref(false); const update=()=>{compact.value=!!container.value && container.value.clientWidth<630}; onMounted(update); onBeforeUnmount(()=>{}); return {container,compact} }
