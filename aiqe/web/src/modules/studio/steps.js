import { ref } from 'vue'

export const draft = ref(null)
export const labels = {
  open: '打开页面',
  click: '点击',
  fill: '输入',
  select: '选择',
  check: '勾选',
  visible: '断言可见',
  text: '断言文本',
  http: 'HTTP 请求',
  extract: '提取字段',
  assert: '断言字段',
  query: '收藏查询',
  mock: '模拟响应',
  tap: 'APP 点击',
  type: 'APP 输入',
  appText: 'APP 断言',
  include: '公共步骤',
}
export const pretty = (x) => JSON.stringify(x, null, 2)
export const ui = ['click', 'fill', 'select', 'check', 'visible', 'text', 'tap', 'type', 'appText']
export function recordDraft(pid, record, events) {
  const isApi = events.every((x) => x.kind === 'API')
  const steps = isApi ? [] : [{ action: 'open', target: '/' }]
  const verbs = { 点击: 'click', 输入: 'fill', 选择: 'select', 勾选: 'check' }
  for (const event of events) {
    if (event.kind === 'API') {
      if (isApi)
        steps.push({ action: 'http', method: event.method, target: event.path, status: event.status, value: {} })
    } else {
      const action = verbs[event.kind]
      const label = JSON.stringify(event.label)
      const target =
        event.selector ||
        (action === 'click'
          ? 'text=' + event.label
          : '[name=' +
            label +
            '],[aria-label=' +
            label +
            '],[placeholder=' +
            label +
            '],[data-testid=' +
            label +
            ']')
      steps.push({
        action,
        target,
        value: ['fill', 'select'].includes(action) ? '{{INPUT_' + steps.length + '}}' : '',
      })
    }
  }
  draft.value = {
    pid,
    asset: {
      name: record.title,
      source: record.id,
      steps,
      notes: isApi
        ? '逐条核对地址、请求参数与期望状态。'
        : '已忽略页面触发的网络事件。请核对起始路径和定位器，填写输入并添加业务断言。',
    },
  }
}

export function fromOpenApi(doc) {
  if (!doc.paths || !(doc.openapi || doc.swagger)) throw Error('请选择 OpenAPI 或 Swagger JSON 文档')
  return Object.entries(doc.paths).flatMap(([path, item]) =>
    Object.entries(item)
      .filter(([m]) => ['get', 'post', 'patch', 'put', 'delete', 'head', 'options'].includes(m))
      .map(([m, op]) => ({
        name: op.summary || op.operationId || m + ' ' + path,
        action: 'http',
        method: m.toUpperCase(),
        target: path.replace(/\{(\w+)\}/g, '{{$1}}'),
        value: {},
        status: Number(Object.keys(op.responses || {}).find((x) => /^2\d\d$/.test(x)) || 200),
      })),
  )
}

export function toEditor(steps) {
  return steps.map((s) => ({
    ...s,
    valueText:
      typeof s.value === 'string' && !['mock', 'assert', 'http'].includes(s.action)
        ? s.value
        : pretty(s.value ?? (s.action === 'http' ? {} : '')),
  }))
}
export function fromEditor(steps) {
  return steps.map(({ valueText, ...step }, i) => {
    try {
      const value =
        ['http', 'mock', 'assert'].includes(step.action) &&
        !(step.target?.startsWith('@') && step.action === 'mock') &&
        step.op !== 'exists'
          ? JSON.parse(valueText)
          : valueText
      return { ...step, value }
    } catch {
      throw Error('第 ' + (i + 1) + ' 步需要 JSON，文本请加双引号')
    }
  })
}
