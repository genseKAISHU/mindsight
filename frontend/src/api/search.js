import http from './http'

/** 全文搜索: q 关键词, tag 可选标签过滤 */
export function searchCards(params) {
  return http.get('/search', { params })
}
