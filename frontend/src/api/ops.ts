/**
 * 观测接口：使用统计（/stats）与数据版本审计（/version）。
 * 两者都是只读，走统一响应包。
 */
import { request } from './client'
import type { UsageStats, VersionPage, VersionQuery } from './types'

export function getStats(days = 14): Promise<UsageStats> {
  return request<UsageStats>({ url: '/stats', method: 'get', params: { days } })
}

export function getVersions(query: VersionQuery = {}): Promise<VersionPage> {
  const params: Record<string, string | number> = {}
  if (query.status) params.status = query.status
  if (query.validity) params.validity = query.validity
  if (query.q) params.q = query.q
  if (query.page) params.page = query.page
  if (query.size) params.size = query.size
  return request<VersionPage>({ url: '/version', method: 'get', params })
}
