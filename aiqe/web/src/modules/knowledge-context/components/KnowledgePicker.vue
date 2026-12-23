<!--
  components/KnowledgePicker.vue — 知识库选择（对话输入栏底部）

  勾选项目知识库（<项目工作空间>/AI-知识库/）里的**文件夹**，
  发消息时这些路径会追加到用户消息里，让智能体自己去读那些文件
  （不向量化 / 不建索引 / 不分块）。

  树的数据来自「知识库」模块的 GET /api/knowledge/tree（只含目录）。
  选中数量显示在按钮上（知识库（N）），具体选了哪些在弹层里看（改选也在弹层里做）。
-->
<template>
  <div class="kb-picker">
    <div class="kb-picker-row">
      <el-popover
        placement="top-start"
        :width="300"
        trigger="click"
        popper-class="kb-popover"
      >
        <template #reference>
          <el-button
            size="small"
            plain
            :icon="FolderOpened"
            :disabled="!projectId"
            :loading="loading"
          >
            知识库<span v-if="selected.length">（{{ selected.length }}）</span>
          </el-button>
        </template>

        <div class="kb-pop">
          <div class="kb-pop-head">
            <span class="kb-pop-title">选择知识库文件夹</span>
            <el-button size="small" text :disabled="!selected.length" @click="clearAll">
              清空
            </el-button>
          </div>

          <div v-loading="loading" class="kb-pop-tree">
            <el-tree
              ref="treeRef"
              :data="treeData"
              :props="{ label: 'name', children: 'children' }"
              node-key="id"
              show-checkbox
              check-strictly
              :expand-on-click-node="false"
              empty-text="当前项目的知识库还没有文件夹"
              @check="onCheck"
            >
              <template #default="{ data }">
                <span class="kb-node">
                  <el-icon class="kb-node-icon"><FolderOpened /></el-icon>
                  <span class="kb-node-name">{{ data.name }}</span>
                </span>
              </template>
            </el-tree>
          </div>

          <div class="kb-pop-tip">
            选中的文件夹会在发消息时告诉智能体，智能体自己去读里面的文件
          </div>
        </div>
      </el-popover>

      <span class="kb-hint" v-if="!selected.length && projectId">未选择知识库</span>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import { FolderOpened } from '@element-plus/icons-vue'

import { knowledgeApi } from '../../../api/knowledge.js'
import { useChatStore } from '../../../stores/chat.js'
import { useCurrentProjectStore } from '../../../stores/currentProject.js'

const chat = useChatStore()
const projectStore = useCurrentProjectStore()

const projectId = computed(() => projectStore.currentProjectId || '')

const treeRef = ref(null)
const treeNodes = ref([])   // 后端返回的目录树（只含目录）
const loading = ref(false)

// 知识库根节点在树里的占位 key（它本身不对应某个磁盘子目录）
const ROOT_KEY = '__kb_root__'

/** 后端目录树 → el-tree 数据（id 用相对路径，天然唯一） */
function buildTreeNodes(nodes) {
  return (nodes || []).map((n) => ({
    id: n.path,
    name: n.name,
    path: n.path,
    children: buildTreeNodes(n.children || []),
  }))
}

const treeData = computed(() => [{
  id: ROOT_KEY,
  name: 'AI-知识库',
  path: '',
  children: buildTreeNodes(treeNodes.value),
}])

/**
 * 已选的文件夹（只读展示用）
 *
 * 从「树里勾中的节点」换算成「相对知识库根的路径」。
 * 勾了根节点（整个知识库）就不列子文件夹 —— 根已经包含它们了。
 */
const selected = computed(() => {
  const paths = chat.knowledgePaths || []
  if (paths.includes('')) {
    return [{ path: '', name: 'AI-知识库（全部）' }]
  }
  return paths.map((p) => ({
    path: p,
    name: p.split('/').filter(Boolean).pop() || 'AI-知识库',
  }))
})

/** 树里要打勾的节点 key（相对路径 → 树节点 id） */
const checkedKeys = computed(() => (chat.knowledgePaths || []).map((p) => p || ROOT_KEY))

/**
 * 树的数据或勾选状态变了 → 把勾选同步回 el-tree
 *
 * setCheckedKeys 不会触发 el-tree 的 check 事件，所以不会死循环。
 */
watch([treeData, checkedKeys], async () => {
  await nextTick()
  treeRef.value?.setCheckedKeys(checkedKeys.value)
})

/** 勾选变化 → 写回 store（并按项目记住） */
function onCheck() {
  const keys = treeRef.value?.getCheckedKeys() || []
  const paths = keys.map((k) => (k === ROOT_KEY ? '' : k))
  chat.setKnowledgePaths(paths)
}

function clearAll() {
  chat.setKnowledgePaths([])
  treeRef.value?.setCheckedKeys([])
}

/** 拉当前项目的知识库文件夹树 */
async function loadTree() {
  if (!projectId.value) {
    treeNodes.value = []
    return
  }
  loading.value = true
  try {
    const r = await knowledgeApi.tree(projectId.value)
    if (r.ok) {
      treeNodes.value = r.data?.nodes || []
    } else {
      treeNodes.value = []
      ElMessage.error(r.message || '加载知识库文件夹失败')
    }
  } catch {
    treeNodes.value = []
  } finally {
    loading.value = false
  }
}

// 切项目 → 换一棵知识库树，换一份选择
watch(projectId, async (id) => {
  chat.loadKnowledgePaths(id || '')
  await loadTree()
})

onMounted(async () => {
  chat.loadKnowledgePaths(projectId.value)
  await loadTree()
})
</script>

<style scoped>
/* 底栏形态：按钮 + 未选提示/已选标签横向一行（放得下就一行，放不下自动换行） */
.kb-picker {
  display: flex;
  min-width: 0;
}

.kb-picker-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  min-width: 0;
}

.kb-hint {
  font-size: 12px;
  color: var(--color-text-3);
}

/* 弹层内容（popover 不是 scoped 的一部分，用 :deep 处理内部） */
.kb-pop {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.kb-pop-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.kb-pop-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text);
}

.kb-pop-tree {
  max-height: 260px;
  overflow-y: auto;
}

.kb-node {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  font-size: 13px;
}

.kb-node-icon {
  color: var(--color-primary);
  flex: none;
}

.kb-node-name {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kb-pop-tip {
  font-size: 11px;
  color: var(--color-text-3);
  line-height: 1.5;
  border-top: 1px solid var(--color-border);
  padding-top: 6px;
}
</style>
