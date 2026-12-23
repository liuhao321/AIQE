export function sensitiveKey(key, value='') {
  return /(pass(word|wd)?|pwd|secret|token|access_key|api_key|private_key|authorization|cookie|redis_url|rabbitmq_url|connection_string)/i.test(key) ||
    /:\/\/[^/\s]+@/.test(value)
}
