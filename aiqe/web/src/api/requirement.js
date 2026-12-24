export async function get(){return {ok:true,data:[]}}
export const requirementApi={list:get,detail:get,create:async()=>({ok:true}),update:async()=>({ok:true})}
export const caseTreeApi={tree:get}
export async function designCases(){return {ok:true,data:[]}}
