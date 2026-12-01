/** 离线同步队列：localStorage 暂存未同步数据，在线时批量回传。
 *  普通登记走 /api/offline/sync 批量；样瓶复测请求逐条 POST 到领取单接口，
 *  保证恢复联网时多个复采请求按手机端填写顺序先后抵达、服务端按序编号。 */
import { request } from '@/api/client'

const OFFLINE_KEY = 'watershed_patrol_offline_queue'
const SYNC_STATUS_KEY = 'watershed_patrol_sync_status'

export interface OfflineEntry {
  id: string // uuid
  module: string
  routeId?: number
  /** record=普通模块登记（默认）；retest=样瓶复测请求 */
  kind?: 'record' | 'retest'
  /** kind=retest 时关联的样瓶复测领取单 id */
  retestPickupId?: number
  values: Record<string, string>
  createdAt: string
}

export interface SyncStatus {
  lastSyncTime: string | null
  pendingCount: number
  totalSynced: number
  totalFailed: number
  lastError: string | null
  isOnline: boolean
}

/** 获取当前在线状态 */
export function isOnline(): boolean {
  return typeof navigator !== 'undefined' ? navigator.onLine : true
}

/** 获取离线队列 */
export function getOfflineQueue(): OfflineEntry[] {
  try {
    const raw = localStorage.getItem(OFFLINE_KEY)
    return raw ? (JSON.parse(raw) as OfflineEntry[]) : []
  } catch {
    return []
  }
}

/** 获取复测请求队列条数（用于领取单页徽标） */
export function getRetestQueueCount(): number {
  return getOfflineQueue().filter((entry) => entry.kind === 'retest').length
}

/** 获取同步状态 */
export function getSyncStatus(): SyncStatus {
  try {
    const raw = localStorage.getItem(SYNC_STATUS_KEY)
    if (raw) {
      const saved = JSON.parse(raw) as Partial<SyncStatus>
      return {
        lastSyncTime: saved.lastSyncTime || null,
        pendingCount: saved.pendingCount || 0,
        totalSynced: saved.totalSynced || 0,
        totalFailed: saved.totalFailed || 0,
        lastError: saved.lastError || null,
        isOnline: isOnline(),
      }
    }
  } catch { /* ignore */ }
  return {
    lastSyncTime: null,
    pendingCount: 0,
    totalSynced: 0,
    totalFailed: 0,
    lastError: null,
    isOnline: isOnline(),
  }
}

/** 保存同步状态 */
function saveSyncStatus(status: Partial<SyncStatus>): void {
  const current = getSyncStatus()
  const merged = { ...current, ...status }
  localStorage.setItem(SYNC_STATUS_KEY, JSON.stringify(merged))
}

function newEntryId(): string {
  return crypto.randomUUID
    ? crypto.randomUUID()
    : `offline_${Date.now()}_${Math.random().toString(36).slice(2)}`
}

/** 添加到离线队列（断网时使用） */
export function enqueueOffline(entry: Omit<OfflineEntry, 'id' | 'createdAt'>): void {
  const queue = getOfflineQueue()
  queue.push({
    ...entry,
    id: newEntryId(),
    createdAt: new Date().toISOString(),
  })
  localStorage.setItem(OFFLINE_KEY, JSON.stringify(queue))
  saveSyncStatus({ pendingCount: queue.length })
}

/** 暂存一条样瓶复测请求（离线监测员现场读数，恢复联网后按入队顺序先后回传） */
export function enqueueRetestRequest(
  retestPickupId: number,
  values: Record<string, string>,
): void {
  enqueueOffline({
    module: 'retest_pickup',
    kind: 'retest',
    retestPickupId,
    values,
  })
}

/** 从队列移除已同步项 */
function removeFromQueue(ids: string[]): void {
  const idSet = new Set(ids)
  const remaining = getOfflineQueue().filter((e) => !idSet.has(e.id))
  localStorage.setItem(OFFLINE_KEY, JSON.stringify(remaining))
  saveSyncStatus({ pendingCount: remaining.length })
}

export interface SyncResult {
  synced: number
  failed: number
  errors: string[]
}

/** 逐条同步复测请求（顺序抵达），再批量同步普通登记数据 */
export async function syncOfflineQueue(): Promise<SyncResult> {
  const queue = getOfflineQueue()
  if (queue.length === 0) {
    return { synced: 0, failed: 0, errors: [] }
  }

  const errors: string[] = []
  let synced = 0
  let failed = 0
  const removedIds: string[] = []

  // 1) 复测请求：严格按队列顺序逐条发送，每条都是一个独立 HTTP 请求
  const retestEntries = queue.filter((entry) => entry.kind === 'retest' && entry.retestPickupId)
  for (const entry of retestEntries) {
    try {
      const response = await request(
        `/api/retest_pickup/${entry.retestPickupId}/retest-requests`,
        { method: 'POST', body: JSON.stringify(entry.values) },
      )
      const result = (await response.json()) as { ok?: boolean; message?: string }
      if (response.ok && result.ok) {
        synced += 1
        removedIds.push(entry.id)
      } else {
        failed += 1
        errors.push(`复测请求回传失败：${result.message || response.status}`)
      }
    } catch (error) {
      failed += 1
      errors.push(error instanceof Error ? error.message : '复测请求同步失败')
    }
  }

  // 2) 普通登记：组装批量数据一次回传（保持原有契约）
  const recordEntries = queue.filter((entry) => !(entry.kind === 'retest' && entry.retestPickupId))
  if (recordEntries.length > 0) {
    const batch = recordEntries.map((entry) => ({
      _module: entry.module,
      _route_id: entry.routeId,
      ...entry.values,
    }))
    try {
      const response = await request('/api/offline/sync', {
        method: 'POST',
        body: JSON.stringify({ batch }),
      })
      const result = (await response.json()) as {
        synced?: number
        failed?: number
        errors?: string[]
      }
      const batchSynced = result.synced || 0
      const batchFailed = result.failed || 0
      synced += batchSynced
      failed += batchFailed
      errors.push(...(result.errors || []))
      // 后端按数组顺序写入；成功的前 batchSynced 条对应队列里的普通条目
      recordEntries.slice(0, Math.min(batchSynced, recordEntries.length))
        .forEach((entry) => removedIds.push(entry.id))
    } catch (error) {
      failed += recordEntries.length
      const msg = error instanceof Error ? error.message : '同步请求失败'
      errors.push(msg)
    }
  }

  if (removedIds.length) removeFromQueue(removedIds)

  saveSyncStatus({
    lastSyncTime: new Date().toISOString(),
    totalSynced: getSyncStatus().totalSynced + synced,
    totalFailed: getSyncStatus().totalFailed + failed,
    lastError: errors.length ? errors[0] : null,
  })

  return { synced, failed, errors }
}

/** 监听网络状态变化，自动触发同步 */
export function setupAutoSync(): void {
  if (typeof window === 'undefined') return

  const handleOnline = async () => {
    saveSyncStatus({ isOnline: true })
    const queue = getOfflineQueue()
    if (queue.length > 0) {
      console.log(`[离线同步] 恢复在线，尝试同步 ${queue.length} 条数据`)
      await syncOfflineQueue()
    }
  }

  const handleOffline = () => {
    saveSyncStatus({ isOnline: false })
    console.log('[离线同步] 网络已断开，数据将暂存本地')
  }

  window.addEventListener('online', handleOnline)
  window.addEventListener('offline', handleOffline)
}
