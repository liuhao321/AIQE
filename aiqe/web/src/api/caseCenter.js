export function casesFor(projectId, type='manual') { return { propose: async data => ({ok:true,data:{added:Array.isArray(data?.cases)?data.cases.length:0}}) } }
