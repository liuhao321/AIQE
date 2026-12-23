import { onBeforeUnmount, onMounted, ref } from 'vue'

// 表格可用宽度还取决于侧栏和对话面板，不能只按窗口宽度判断。
export function useCompactTable(minWidth) {
  const container = ref(null)
  const compact = ref(false)
  let observer
  onMounted(() => {
    observer = new ResizeObserver(([entry]) => {
      if (entry.contentRect.width > 0) compact.value = entry.contentRect.width < minWidth
    })
    observer.observe(container.value)
  })
  onBeforeUnmount(() => observer?.disconnect())
  return { container, compact }
}
