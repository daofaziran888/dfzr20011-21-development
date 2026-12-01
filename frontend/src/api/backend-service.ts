import { fetchJson, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export type RetestWorkflow = {
  pickup: EntryRow
  original_sample: EntryRow | null
  candidates: EntryRow[]
  receipts: EntryRow[]
  alert: EntryRow | null
  same_point_other_samples: EntryRow[]
  suggested_conclusion: string | null
}

export type RetestTrace = {
  found: boolean
  message?: string
  registration: string
  section: string
  retest_status: string
  original_sample: EntryRow | null
  pickups: EntryRow[]
  candidates: EntryRow[]
  alerts: EntryRow[]
  receipts: EntryRow[]
  same_point_other_date_samples: EntryRow[]
}

export type ReviewPayload = {
  conclusion: string
  candidate_id?: number
  reviewer?: string
  remark?: string
}

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) throw new Error('业务数据读取失败')
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ═══════════════════════════════════════════════════════
// 样瓶复测领取单 / 告警复核
// ═══════════════════════════════════════════════════════

export async function getRetestWorkflow(pickupId: number): Promise<RetestWorkflow> {
  return fetchJson<RetestWorkflow>(`/api/retest_pickup/${pickupId}/workflow`)
}

export async function getRetestTrace(
  registration: string,
  section?: string,
): Promise<RetestTrace> {
  const query = new URLSearchParams({ 原登记编号: registration })
  if (section) query.set('河段', section)
  return fetchJson<RetestTrace>(`/api/cross/retest/trace?${query.toString()}`)
}

export async function submitRetestRequest(
  pickupId: number,
  values: Record<string, string | boolean>,
): Promise<ActionResult & { entry?: EntryRow }> {
  const response = await request(`/api/retest_pickup/${pickupId}/retest-requests`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}

export async function adoptRetestCandidate(
  pickupId: number,
  candidateId: number,
  operator = '王河长',
): Promise<ActionResult> {
  const response = await request(
    `/api/retest_pickup/${pickupId}/candidates/${candidateId}/adopt`,
    { method: 'POST', body: JSON.stringify({ 采纳人: operator }) },
  )
  return await response.json()
}

export async function reviewWaterAlert(
  alertId: number,
  payload: ReviewPayload,
): Promise<ActionResult & { entry?: EntryRow }> {
  const response = await request(`/api/water_alert/${alertId}/review`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return await response.json()
}

export async function adjustWarningThreshold(
  thresholdId: number,
  values: Record<string, string>,
): Promise<ActionResult & { entry?: EntryRow }> {
  const response = await request(`/api/warning/${thresholdId}/adjust`, {
    method: 'POST',
    body: JSON.stringify(values),
  })
  return await response.json()
}
