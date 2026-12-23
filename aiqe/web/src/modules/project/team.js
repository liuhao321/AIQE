import { http } from '../../api/http.js'


export function projectTeam(pid) {
  const root = '/projects/'+encodeURIComponent(pid)
  async function unwrap(call) {
    const r = await call
    if (!r.ok) throw new Error(r.message || '项目数据操作失败')
    return r.data
  }
  return {
    members:()=>unwrap(http.get(root+'/members')),
    options:()=>unwrap(http.get(root+'/member-options')),
    assign:body=>unwrap(http.put(root+'/members',body)),
    remove:uid=>unwrap(http.del(root+'/members/'+encodeURIComponent(uid))),
    preview:()=>unwrap(http.get(root+'/initialization')),
    init:data=>unwrap(http.post(root+'/initialize',data)),
  }
}
