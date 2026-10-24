/* api/proxy.js — 接口文档在线调试：服务端转发请求（绕过浏览器 CORS）*/
import { http } from './http.js'

export const proxyApi = {
  request: (body) => http.post('/proxy/request', body),
}
