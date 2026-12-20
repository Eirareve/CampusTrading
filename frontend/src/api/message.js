import request from '@/utils/request'

const base = '/messages'
const conversationPath = (id) => `${base}/conversations/${encodeURIComponent(String(id))}`
const data = (promise) => promise.then((response) => response.data)

export function createConversation(productId) {
  return data(request.post(`${base}/conversations`, { product_id: String(productId) }))
}

export function createSubjectConversation(kind, id) {
  const fields = { product: 'product_id', lost_found: 'lost_found_id', errand: 'errand_id' }
  if (!Object.hasOwn(fields, kind)) return Promise.reject(new Error('Invalid subject type'))
  return data(request.post(`${base}/conversations`, { [fields[kind]]: String(id) }))
}

export function fetchConversations({ page = 1, page_size = 20 } = {}, config = {}) {
  return data(request.get(`${base}/conversations`, { ...config, params: { page, page_size } }))
}

export function fetchConversation(id, config = {}) {
  return data(request.get(conversationPath(id), config))
}

export function fetchMessages(id, { page_size = 30, before_id = null } = {}, config = {}) {
  const params = { page: 1, page_size }
  if (before_id) params.before_id = String(before_id)
  return data(request.get(`${conversationPath(id)}/messages`, { ...config, params }))
}

export function sendMessage(id, content) {
  return data(request.post(`${conversationPath(id)}/messages`, { content }))
}

export function markMessagesRead(id, throughId, config = {}) {
  return data(request.patch(
    `${conversationPath(id)}/read`,
    { through_message_id: String(throughId) },
    config,
  ))
}

export function fetchUnreadCount(config = {}) {
  return data(request.get(`${base}/unread-count`, config))
}

export function sendImage(id, file, config = {}) {
  const form = new FormData()
  form.append('file', file)
  return data(request.post(`${conversationPath(id)}/images`, form, { timeout: 30000, ...config }))
}

export function fetchMessageImage(id, messageId, config = {}) {
  return request.get(
    `${conversationPath(id)}/messages/${encodeURIComponent(String(messageId))}/image`,
    { ...config, responseType: 'blob' },
  )
}
