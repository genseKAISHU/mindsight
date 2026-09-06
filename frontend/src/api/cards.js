import http from './http'

export function listCards(params) {
  return http.get('/cards', { params })
}

export function getCard(id) {
  return http.get(`/cards/${id}`)
}

export function createCard(data) {
  return http.post('/cards', data)
}

export function updateCard(id, data) {
  return http.put(`/cards/${id}`, data)
}

export function deleteCard(id) {
  return http.delete(`/cards/${id}`)
}

export function listTags() {
  return http.get('/tags')
}
