import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useCurrentProjectStore } from '../../stores/currentProject'
import { http } from '../../api/http'
import './projectDesk.css'

export function useDesk(){
  const project=useCurrentProjectStore()
  const pid=project.currentProjectId
  const busy=ref(false),error=ref('')
  async function api(method,path,...args){
    const res=await http[method]('/studio/'+pid+path,...args)
    if(!res.ok)throw Error(res.message||'操作失败')
    return res.data
  }
  async function task(fn,confirm){
    if(busy.value)return
    busy.value=true
    error.value=''
    try{
      if(confirm)await ElMessageBox.confirm(confirm,'确认操作',{type:'warning',confirmButtonText:'确认',cancelButtonText:'取消'})
      await fn()
    }catch(e){
      if(e instanceof Error){error.value=e.message;ElMessage.error(e.message)}
    }finally{busy.value=false}
  }
  return {project,pid,api,busy,error,task}
}
