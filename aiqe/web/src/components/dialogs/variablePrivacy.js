export function sensitiveKey(key,value){ return /pass|secret|token|key/i.test(String(key||'')) }
