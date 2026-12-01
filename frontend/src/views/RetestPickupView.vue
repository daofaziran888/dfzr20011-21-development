<template>
  <section class="retest-page" data-testid="retest-pickup-page">
    <header class="page-head">
      <div class="head-text">
        <h2>样瓶复测领取单</h2>
        <p class="page-desc">
          按<b>原登记编号</b>与<b>河段</b>追踪复测状态：查看本河段哪些样瓶还需现场复采；
          复测读数逐份到达、采纳唯一正式结果并签发回执，再凭本单办理告警复核。
        </p>
      </div>
      <div class="page-actions">
        <span v-if="!online" class="offline-badge" data-testid="retest-offline-indicator">
          离线模式 · 复测请求将暂存本机
        </span>
        <button
          v-if="!online && retestQueueCount > 0"
          class="btn primary"
          data-testid="retest-sync-now"
          type="button"
          :disabled="syncing"
          @click="syncNow"
        >
          {{ syncing ? '正在顺序回传…' : `恢复联网后同步复测请求(${retestQueueCount})` }}
        </button>
        <button class="btn" data-testid="retest-refresh" type="button" @click="reloadAll">刷新</button>
        <button class="btn" data-testid="export-pickup" type="button" @click="exportPickups">导出领取单清单</button>
      </div>
    </header>

    <div class="stat-row">
      <article class="stat-card" data-testid="stat-total">
        <span class="stat-label">领取单（按瓶）</span>
        <strong class="stat-value">{{ pickups.length }}</strong>
      </article>
      <article class="stat-card" data-testid="stat-waiting">
        <span class="stat-label">待现场复采</span>
        <strong class="stat-value">{{ countByStatus('待现场复采') }}</strong>
      </article>
      <article class="stat-card" data-testid="stat-incoming">
        <span class="stat-label">回传待采纳</span>
        <strong class="stat-value">{{ countByStatus('复测回传中') }}</strong>
      </article>
      <article class="stat-card" data-testid="stat-done">
        <span class="stat-label">已办结·领取单已使用</span>
        <strong class="stat-value">{{ countByStatus('已办结') }}</strong>
      </article>
    </div>

    <form class="filter-bar" data-testid="retest-filter-form" @submit.prevent="applyFilter">
      <label class="filter-item">
        <span>原登记编号</span>
        <input
          v-model="filterRegistration"
          data-testid="filter-原登记编号"
          placeholder="如 WATE-20261128-07"
        />
      </label>
      <label class="filter-item">
        <span>河段</span>
        <input v-model="filterSection" list="section-options" data-testid="filter-河段" placeholder="如 淠河中段" />
        <datalist id="section-options">
          <option v-for="section in sectionOptions" :key="section" :value="section" />
        </datalist>
      </label>
      <button class="btn primary" data-testid="retest-query" type="submit">按编号+河段追踪</button>
      <button class="btn ghost" data-testid="retest-reset" type="button" @click="resetFilter">重置条件</button>
    </form>

    <p class="trace-rule" data-testid="trace-rule">
      🔎 筛选严格匹配原登记编号与河段；同一点位不同日期的例行采样（如 WATE-20261201-09 / YP-09）
      只作对照，<b>不会</b>计为 07 瓶已复测。
    </p>

    <p v-if="errorMessage" class="error-text banner" data-testid="retest-error">{{ errorMessage }}</p>
    <p v-if="notice" class="ok-text banner" data-testid="retest-notice">{{ notice }}</p>

    <div class="pickup-list">
      <article
        v-for="p in filteredPickups"
        :key="p.id"
        class="pickup-card"
        :data-testid="`pickup-card-${p.id}`"
        :data-bottle="f(p, '样瓶编号')"
        :data-registration="f(p, '原登记编号')"
        :data-status="String(p.status)"
      >
        <header class="pickup-head">
          <div class="pickup-title">
            <span class="pickup-code" data-testid="pickup-code" :data-pickup-id="p.id">{{ f(p, '登记编号') }}</span>
            <h3 data-testid="pickup-bottle" :data-pickup-id="p.id">
              {{ f(p, '样瓶编号') }} · {{ f(p, '采样断面') }}
            </h3>
          </div>
          <span
            class="badge"
            :class="usabilityClass(String(p.status))"
            :data-testid="`pickup-status-${p.id}`"
          >
            {{ usabilityText(String(p.status)) }}
          </span>
        </header>

        <dl class="pickup-meta">
          <div><dt>河段</dt><dd data-testid="pickup-section" :data-pickup-id="p.id">{{ f(p, '河段') }}</dd></div>
          <div>
            <dt>原登记编号</dt>
            <dd>
              <code data-testid="pickup-original-reg" :data-pickup-id="p.id">{{ f(p, '原登记编号') }}</code>
              <button class="link" :data-testid="`trace-${p.id}`" type="button" @click="openTrace(p)">
                追溯复测状态
              </button>
            </dd>
          </div>
          <div>
            <dt>最初低值读数</dt>
            <dd>
              <strong class="low-reading" data-testid="pickup-original-reading" :data-pickup-id="p.id">
                {{ f(p, '原始读数') }}
              </strong>
              （{{ f(p, '原指标') }} · 告警 {{ f(p, '触发告警编号') }} · 阈值 {{ f(p, '阈值下限') }}~{{ f(p, '阈值上限') }}）
            </dd>
          </div>
          <div>
            <dt>领取人 / 复采时限</dt>
            <dd>{{ f(p, '领取人') }} ｜ 时限 {{ f(p, '复测时限') }}</dd>
          </div>
        </dl>

        <div class="candidate-block" :data-testid="`candidates-${p.id}`">
          <h4 class="block-title">
            复测读数候选
            <span class="block-count">{{ workflowOf(p.id)?.candidates.length ?? 0 }} 份</span>
          </h4>

          <div
            v-for="c in workflowOf(p.id)?.candidates ?? []"
            :key="c.id"
            class="candidate-card"
            :data-testid="`candidate-card-${c.id}`"
            :data-status="String(c.status)"
          >
            <div class="candidate-head">
              <span class="cand-reading" :class="readingTone(c, p)" data-testid="candidate-reading">
                {{ f(c, '复测读数') }}
              </span>
              <span class="badge" :class="candidateBadgeClass(String(c.status))" data-testid="candidate-status">
                {{ c.status }}
              </span>
            </div>
            <ul class="cand-meta">
              <li>复测人：<b data-testid="candidate-person">{{ f(c, '复测人') }}</b></li>
              <li>复测时间：{{ f(c, '复测时间') }}</li>
              <li>到达次序：第 {{ f(c, '到达序号') }} 个 · {{ f(c, '到达时间') }}</li>
              <li>采样方式：{{ f(c, '采样方式') }}（{{ f(c, '采样要求核验') }} / {{ f(c, '时限核验') }}）</li>
              <li v-if="raw(c, '来源说明')" class="cand-source">{{ raw(c, '来源说明') }}</li>
            </ul>
            <div class="cand-actions">
              <button
                v-if="String(c.status) === '待采纳' && canAdopt(p)"
                class="btn primary"
                :data-testid="`adopt-candidate-${c.id}`"
                type="button"
                :disabled="busyAdoptId === c.id"
                @click="adopt(p, c)"
              >
                {{ busyAdoptId === c.id ? '采纳中…' : '采纳为正式复测' }}
              </button>
              <button
                v-if="raw(c, '正式回执编号')"
                class="btn"
                :data-testid="`view-receipt-${c.id}`"
                type="button"
                @click="viewReceipt(p, c)"
              >
                查看正式回执 {{ raw(c, '正式回执编号') }}
              </button>
              <span
                v-if="String(c.status) === '待复查材料'"
                class="retain-note"
                data-testid="retained-material"
              >
                ✅ 有效候选保留为待复查材料（不生成第二份正式回执）
              </span>
            </div>
          </div>

          <div v-if="!(workflowOf(p.id)?.candidates.length)" class="no-candidate" data-testid="no-candidate">
            <p>该瓶还没有复测读数回传。手上的领取单<b>仍可使用</b>，请监测员到现场复采后登记读数。</p>
            <button class="btn primary" :data-testid="`open-retest-form-${p.id}`" type="button" @click="openRetestForm(p)">
              登记现场复测读数
            </button>
          </div>
        </div>

        <div class="pickup-foot">
          <button
            class="btn"
            :data-testid="`register-retest-${p.id}`"
            type="button"
            :disabled="!canSubmit(p)"
            @click="openRetestForm(p)"
          >
            {{ String(p.status) === '已办结' ? '领取单已使用 · 不能再报正式复测'
              : String(p.status) === '已失效' ? '领取单已失效'
              : '登记复测读数' }}
          </button>
          <button
            v-if="String(p.status) === '已办结'"
            class="btn primary"
            :data-testid="`goto-review-${p.id}`"
            type="button"
            @click="goReview(p)"
          >
            去预警页办理 {{ f(p, '触发告警编号') }} 复核
          </button>
          <button class="btn ghost" :data-testid="`open-trace-${p.id}`" type="button" @click="openTrace(p)">
            回查追溯档案
          </button>
        </div>
      </article>

      <div v-if="!loading && !filteredPickups.length" class="empty-state" data-testid="retest-empty">
        没有符合「原登记编号 + 河段」条件的样瓶复测领取单。
      </div>
      <p v-if="loading" class="loading-state" data-testid="retest-loading">正在读取领取单…</p>
    </div>

    <footer class="page-foot">
      <span>共 {{ pickups.length }} 张领取单（按样瓶）· 数据来自后端样瓶复测领取单模块</span>
    </footer>

    <!-- 复测读数登记弹窗 -->
    <div v-if="formPickup" class="modal-backdrop" data-testid="retest-form-modal" @click.self="closeForm">
      <form class="modal retest-modal" data-testid="retest-form" @submit.prevent="submitRetest">
        <h3>登记现场复测读数 · {{ f(formPickup, '样瓶编号') }}</h3>
        <p class="modal-sub">
          原登记编号 <code>{{ f(formPickup, '原登记编号') }}</code> ｜ {{ f(formPickup, '河段') }}
          ｜ 复采时限 {{ f(formPickup, '复测时限') }}
        </p>
        <label class="create-field">
          <span>复测读数（含单位，如 4.35mg/L）</span>
          <input v-model="form.reading" data-testid="retest-reading" required placeholder="如 4.35mg/L" />
        </label>
        <label class="create-field">
          <span>复测人</span>
          <input v-model="form.person" data-testid="retest-person" required placeholder="现场执行复采的监测员" />
        </label>
        <label class="create-field">
          <span>复测时间</span>
          <input v-model="form.time" type="datetime-local" data-testid="retest-time" required />
        </label>
        <label class="create-field">
          <span>采样方式</span>
          <select v-model="form.method" data-testid="retest-method">
            <option>现场平行双样</option>
            <option>现场单样</option>
            <option>实验室复核样</option>
          </select>
        </label>
        <label class="check-field">
          <input v-model="form.compliant" type="checkbox" data-testid="retest-compliant" />
          <span>本次复采在时限内，且符合采样要求（采样规范、容器与保存条件正常）</span>
        </label>
        <label class="create-field">
          <span>来源 / 说明</span>
          <input v-model="form.source" data-testid="retest-source" placeholder="如 离线监测员现场复采低读数，断网暂存" />
        </label>
        <p v-if="!online" class="offline-note" data-testid="retest-form-offline-note">
          当前处于离线状态：提交后仅暂存本机离线队列；恢复联网时，多条复测请求将按提交先后顺序抵达服务器。
        </p>
        <p v-if="formError" class="error-text" data-testid="retest-form-error">{{ formError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" data-testid="retest-form-cancel" @click="closeForm">取消</button>
          <button class="btn primary" data-testid="submit-retest" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : online ? '提交复测请求' : '暂存到离线队列' }}
          </button>
        </div>
      </form>
    </div>

    <!-- 追溯档案弹窗 -->
    <div v-if="trace" class="modal-backdrop" data-testid="trace-modal" @click.self="trace = null">
      <div class="modal wide" data-testid="trace-detail">
        <div class="modal-head-row">
          <h3>复测状态追溯</h3>
          <button class="btn ghost" data-testid="trace-close" type="button" @click="trace = null">关闭</button>
        </div>
        <p class="modal-sub">
          原登记编号 <code data-testid="trace-registration">{{ trace.registration }}</code>
          <template v-if="trace.section"> ｜ 河段 {{ trace.section }}</template>
          ｜ 追溯结论：<b data-testid="trace-status">{{ trace.retest_status }}</b>
        </p>

        <div v-if="trace.original_sample" class="trace-section" data-testid="trace-original">
          <h4>① 原登记采样（最初低值）</h4>
          <p>
            {{ trace.original_sample['登记编号'] }} ｜ {{ trace.original_sample['采样点'] }}
            ｜ 采样日期 {{ trace.original_sample['采样日期'] || '—' }}
            ｜ {{ trace.original_sample['监测指标'] || '溶解氧' }}
            读数 {{ trace.original_sample['溶解氧'] ?? trace.original_sample['pH值'] ?? '—' }}
            ｜ 负责人 {{ trace.original_sample['负责人'] }}
          </p>
        </div>

        <div class="trace-section" data-testid="trace-pickups">
          <h4>② 样瓶复测领取单</h4>
          <ul v-if="trace.pickups.length">
            <li v-for="p in trace.pickups" :key="p.id">
              {{ p['登记编号'] }}（{{ p['样瓶编号'] }}，{{ p['河段'] }}）状态：{{ p['status'] }}
              <template v-if="p['正式回执编号']"> ｜ 回执 {{ p['正式回执编号'] }}</template>
            </li>
          </ul>
          <p v-else class="muted">该河段下没有匹配的领取单。</p>
        </div>

        <div class="trace-section" data-testid="trace-candidates">
          <h4>③ 复测候选读数（按到达先后）</h4>
          <ul v-if="trace.candidates.length">
            <li v-for="c in trace.candidates" :key="c.id" :data-testid="`trace-candidate-${c.id}`">
              第{{ c['到达序号'] }}个到达：{{ c['复测读数'] }} ｜ 复测人 {{ c['复测人'] }}
              ｜ {{ c['复测时间'] }} ｜ 状态 <b>{{ c['status'] }}</b>
              <template v-if="c['正式回执编号']"> ｜ 正式回执 {{ c['正式回执编号'] }}</template>
            </li>
          </ul>
          <p v-else class="muted">暂无复测候选——该瓶仍待现场复采。</p>
        </div>

        <div class="trace-section" data-testid="trace-alerts">
          <h4>④ 关联告警与复核</h4>
          <ul v-if="trace.alerts.length">
            <li v-for="a in trace.alerts" :key="a.id">
              {{ a['告警编号'] }}：{{ a['status'] }}
              <template v-if="a['复核结论']"> ｜ 复核结论 {{ a['复核结论'] }}（{{ a['复核人'] }} @ {{ a['复核时间'] }}）</template>
            </li>
          </ul>
          <p v-else class="muted">暂无关联告警。</p>
        </div>

        <div class="trace-section warn-section" data-testid="trace-same-point">
          <h4>⚠ 同点位不同日期采样对照（不计为本瓶复测）</h4>
          <ul v-if="trace.same_point_other_date_samples.length">
            <li v-for="s in trace.same_point_other_date_samples" :key="s.id" :data-testid="`same-point-${s.id}`">
              {{ s['登记编号'] }} ｜ 样瓶 {{ s['样瓶编号'] || '—' }} ｜ 日期 {{ s['采样日期'] || '—' }}
              ｜ 读数 溶解氧 {{ s['溶解氧'] ?? '—' }} ｜ {{ s['备注说明'] }}
            </li>
          </ul>
          <p v-else class="muted">没有同点位其他日期采样。</p>
        </div>
      </div>
    </div>

    <!-- 正式回执弹窗 -->
    <div v-if="receiptDetail" class="modal-backdrop" data-testid="receipt-modal" @click.self="receiptDetail = null">
      <div class="modal" data-testid="receipt-detail">
        <div class="modal-head-row">
          <h3>复测正式回执</h3>
          <button class="btn ghost" data-testid="receipt-close" type="button" @click="receiptDetail = null">关闭</button>
        </div>
        <table class="receipt-table" data-testid="receipt-fields">
          <tbody>
            <tr><th>回执编号</th><td data-testid="receipt-no">{{ receiptDetail['回执编号'] }}</td></tr>
            <tr><th>原登记编号 / 样瓶</th><td>{{ receiptDetail['原登记编号'] }} ｜ {{ receiptDetail['样瓶编号'] }}</td></tr>
            <tr><th>河段 / 断面</th><td>{{ receiptDetail['河段'] }} ｜ {{ receiptDetail['采样断面'] }}</td></tr>
            <tr><th>采纳读数</th><td><b data-testid="receipt-reading">{{ receiptDetail['采纳读数'] }}</b>（{{ receiptDetail['指标'] }}）</td></tr>
            <tr><th>复测人 / 复测时间</th><td data-testid="receipt-person">{{ receiptDetail['复测人'] }} ｜ {{ receiptDetail['复测时间'] }}</td></tr>
            <tr><th>采样与时限核验</th><td>{{ receiptDetail['采样要求核验'] }} ｜ {{ receiptDetail['时限核验'] }}</td></tr>
            <tr><th>签发人 / 签发时间</th><td>{{ receiptDetail['签发人'] }} ｜ {{ receiptDetail['签发时间'] }}</td></tr>
            <tr><th>关联候选</th><td>{{ receiptDetail['候选编号'] }}（唯一正式复测）</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  adoptRetestCandidate,
  downloadEntries,
  getRetestTrace,
  getRetestWorkflow,
  listEntries,
  submitRetestRequest,
  type RetestTrace,
  type RetestWorkflow,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'
import {
  enqueueRetestRequest,
  getOfflineQueue,
  getRetestQueueCount,
  isOnline,
  syncOfflineQueue,
} from '@/utils/offline-queue'

const route = useRoute()
const router = useRouter()

const pickups = ref<EntryRow[]>([])
const workflows = ref<Record<number, RetestWorkflow>>({})
const loading = ref(false)
const errorMessage = ref('')
const notice = ref('')

const filterRegistration = ref(String(route.query.registration ?? ''))
const filterSection = ref(String(route.query.section ?? ''))
const appliedRegistration = ref(filterRegistration.value)
const appliedSection = ref(filterSection.value)

const online = ref(isOnline())
const retestQueueCount = ref(getRetestQueueCount())
const syncing = ref(false)
const busyAdoptId = ref<number | null>(null)

const formPickup = ref<EntryRow | null>(null)
const submitting = ref(false)
const formError = ref('')
const form = ref({ reading: '', person: '李监测', time: nowLocalInput(), method: '现场平行双样', compliant: true, source: '' })

const trace = ref<RetestTrace | null>(null)
const receiptDetail = ref<EntryRow | null>(null)

let noticeTimer: ReturnType<typeof setTimeout> | null = null
let interval: ReturnType<typeof setInterval> | null = null

function nowLocalInput(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function f(row: EntryRow | null | undefined, key: string): string {
  if (!row) return '—'
  const value = row[key]
  return value === null || value === undefined || value === '' ? '—' : String(value)
}

function raw(row: EntryRow | null | undefined, key: string): string {
  if (!row) return ''
  const value = row[key]
  return value === null || value === undefined ? '' : String(value)
}

function showNotice(text: string): void {
  notice.value = text
  if (noticeTimer) clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 6000)
}

const sectionOptions = computed(() => {
  const set = new Set<string>()
  for (const p of pickups.value) {
    const section = raw(p, '河段')
    if (section) set.add(section)
  }
  return [...set]
})

const filteredPickups = computed(() => {
  const reg = appliedRegistration.value.trim().toLowerCase()
  const section = appliedSection.value.trim().toLowerCase()
  return pickups.value.filter((p) => {
    if (reg && !raw(p, '原登记编号').toLowerCase().includes(reg)) return false
    if (section && !raw(p, '河段').toLowerCase().includes(section)) return false
    return true
  })
})

function countByStatus(status: string): number {
  return pickups.value.filter((p) => String(p.status) === status).length
}

function workflowOf(pickupId: number): RetestWorkflow | undefined {
  return workflows.value[pickupId]
}

function usabilityText(status: string): string {
  switch (status) {
    case '待现场复采': return '领取单可用 · 待现场复采'
    case '复测回传中': return '领取单可用 · 候选待采纳'
    case '已办结': return '领取单已使用 · 回执已签发'
    case '已失效': return '领取单已失效'
    default: return status
  }
}

function usabilityClass(status: string): string {
  if (status === '已办结') return 'badge-done'
  if (status === '已失效') return 'badge-dead'
  if (status === '复测回传中') return 'badge-warn'
  return 'badge-active'
}

function candidateBadgeClass(status: string): string {
  if (status === '已采纳') return 'badge-done'
  if (status === '待复查材料') return 'badge-review'
  return 'badge-warn'
}

function parseNumberText(value: string): number | null {
  const match = value.match(/-?\d+(?:\.\d+)?/)
  return match ? Number(match[0]) : null
}

function readingTone(candidate: EntryRow, pickup: EntryRow): string {
  const value = Number(candidate['复测值'] ?? parseNumberText(raw(candidate, '复测读数')))
  if (!Number.isFinite(value)) return ''
  const low = parseNumberText(raw(pickup, '阈值下限'))
  const high = parseNumberText(raw(pickup, '阈值上限'))
  if (low !== null && value < low) return 'tone-low'
  if (high !== null && value > high) return 'tone-high'
  return 'tone-ok'
}

function canAdopt(p: EntryRow): boolean {
  const status = String(p.status)
  return status === '待现场复采' || status === '复测回传中'
}

function canSubmit(p: EntryRow): boolean {
  const status = String(p.status)
  return status !== '已办结' && status !== '已失效'
}

function applyFilter(): void {
  appliedRegistration.value = filterRegistration.value
  appliedSection.value = filterSection.value
}

async function exportPickups(): Promise<void> {
  errorMessage.value = ''
  try {
    const filters: Record<string, string> = {}
    if (appliedRegistration.value.trim()) filters['原登记编号'] = appliedRegistration.value.trim()
    if (appliedSection.value.trim()) filters['河段'] = appliedSection.value.trim()
    await downloadEntries('retest_pickup', filters)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function resetFilter(): void {
  filterRegistration.value = ''
  filterSection.value = ''
  appliedRegistration.value = ''
  appliedSection.value = ''
}

async function loadWorkflows(): Promise<void> {
  const results = await Promise.allSettled(
    pickups.value.map((p) => getRetestWorkflow(Number(p.id))),
  )
  const next: Record<number, RetestWorkflow> = {}
  results.forEach((result, index) => {
    if (result.status === 'fulfilled') {
      next[Number(pickups.value[index].id)] = result.value
    }
  })
  workflows.value = next
}

async function reloadAll(): Promise<void> {
  loading.value = true
  errorMessage.value = ''
  try {
    const page = await listEntries('retest_pickup')
    pickups.value = page.items
    await loadWorkflows()
    retestQueueCount.value = getRetestQueueCount()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '领取单读取失败'
  } finally {
    loading.value = false
  }
}

function openRetestForm(p: EntryRow): void {
  formPickup.value = p
  formError.value = ''
  form.value = {
    reading: '',
    person: raw(p, '领取人') || '李监测',
    time: nowLocalInput(),
    method: '现场平行双样',
    compliant: true,
    source: '',
  }
}

function closeForm(): void {
  formPickup.value = null
  formError.value = ''
}

function normalizeTime(local: string): string {
  // datetime-local: 2026-11-30T09:20 -> 2026-11-30 09:20:00
  if (!local) return ''
  return local.replace('T', ' ') + (local.length === 16 ? ':00' : '')
}

async function submitRetest(): Promise<void> {
  if (!formPickup.value) return
  formError.value = ''
  const values: Record<string, string | boolean> = {
    复测读数: form.value.reading.trim(),
    复测人: form.value.person.trim(),
    复测时间: normalizeTime(form.value.time),
    采样方式: form.value.method,
    符合采样要求: form.value.compliant,
    来源说明: form.value.source.trim() || '手机端现场复采登记',
  }
  if (!values['复测读数'] || !values['复测人'] || !values['复测时间']) {
    formError.value = '请填写复测读数、复测人和复测时间'
    return
  }
  submitting.value = true
  try {
    if (!online.value) {
      enqueueRetestRequest(Number(formPickup.value.id), {
        复测读数: String(values['复测读数']),
        复测人: String(values['复测人']),
        复测时间: String(values['复测时间']),
        采样方式: String(values['采样方式']),
        符合采样要求: String(values['符合采样要求']),
        来源说明: String(values['来源说明']),
      })
      retestQueueCount.value = getRetestQueueCount()
      closeForm()
      showNotice('已离线暂存复测请求；恢复联网后将按提交先后顺序回传')
      return
    }
    const result = await submitRetestRequest(Number(formPickup.value.id), values)
    if (!result.ok) throw new Error(result.message)
    closeForm()
    showNotice(result.message || '复测请求已到达')
    await reloadAll()
  } catch (error) {
    formError.value = error instanceof Error ? error.message : '复测请求提交失败'
  } finally {
    submitting.value = false
  }
}

async function syncNow(): Promise<void> {
  syncing.value = true
  errorMessage.value = ''
  try {
    const result = await syncOfflineQueue()
    retestQueueCount.value = getRetestQueueCount()
    if (result.synced > 0) showNotice(`离线复测请求已按顺序回传 ${result.synced} 条`)
    if (result.failed > 0) errorMessage.value = `同步完成：成功 ${result.synced} 条，失败 ${result.failed} 条；${result.errors[0] ?? ''}`
    await reloadAll()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '同步失败'
  } finally {
    syncing.value = false
  }
}

async function adopt(p: EntryRow, c: EntryRow): Promise<void> {
  busyAdoptId.value = Number(c.id)
  errorMessage.value = ''
  try {
    const result = await adoptRetestCandidate(Number(p.id), Number(c.id), raw(c, '复测人') || '王河长')
    if (!result.ok) throw new Error(result.message)
    showNotice(result.message)
    await reloadAll()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '采纳失败'
  } finally {
    busyAdoptId.value = null
  }
}

async function openTrace(p: EntryRow): Promise<void> {
  try {
    trace.value = await getRetestTrace(raw(p, '原登记编号'), raw(p, '河段'))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '追溯失败'
  }
}

function viewReceipt(p: EntryRow, c: EntryRow): void {
  const wf = workflows.value[Number(p.id)]
  const no = raw(c, '正式回执编号')
  const receipt = wf?.receipts.find((r) => raw(r, '回执编号') === no || raw(r, '登记编号') === no)
  if (receipt) {
    receiptDetail.value = receipt
  } else {
    // 兜底：用候选上的回执字段拼一份展示
    receiptDetail.value = {
      id: Number(c.id),
      status: '已签发',
      pending: false,
      abnormal: false,
      回执编号: no,
      原登记编号: raw(c, '原登记编号'),
      样瓶编号: raw(c, '样瓶编号'),
      河段: raw(c, '河段'),
      采样断面: raw(p, '采样断面'),
      采纳读数: raw(c, '复测读数'),
      指标: raw(c, '指标'),
      复测人: raw(c, '复测人'),
      复测时间: raw(c, '复测时间'),
      采样要求核验: raw(c, '采样要求核验'),
      时限核验: raw(c, '时限核验'),
      签发人: raw(c, '采纳人') || '王河长',
      签发时间: raw(c, '采纳时间'),
      候选编号: raw(c, '候选编号'),
    }
  }
}

function goReview(p: EntryRow): void {
  const alertId = p['告警id'] ?? ''
  void router.push({ path: '/warning', query: alertId ? { alert: String(alertId) } : {} })
}

function handleOnline(): void {
  online.value = true
  retestQueueCount.value = getRetestQueueCount()
}
function handleOffline(): void {
  online.value = false
}

onMounted(async () => {
  window.addEventListener('online', handleOnline)
  window.addEventListener('offline', handleOffline)
  interval = setInterval(() => {
    online.value = isOnline()
    retestQueueCount.value = getRetestQueueCount()
  }, 2000)
  await reloadAll()
  // 从水质采样页「定位复测状态」跳入：预填筛选并自动打开严格追溯档案
  const registration = String(route.query.registration ?? '')
  if (registration) {
    filterRegistration.value = registration
    appliedRegistration.value = registration
    const target = pickups.value.find((p) => raw(p, '原登记编号') === registration)
    if (target) {
      filterSection.value = raw(target, '河段')
      appliedSection.value = raw(target, '河段')
      await openTrace(target)
    }
  }
})

onUnmounted(() => {
  window.removeEventListener('online', handleOnline)
  window.removeEventListener('offline', handleOffline)
  if (interval) clearInterval(interval)
  if (noticeTimer) clearTimeout(noticeTimer)
})
</script>

<style scoped>
.retest-page { max-width: 1080px; margin: 0 auto; }
.head-text { min-width: 0; }
.page-desc { max-width: 760px; line-height: 1.7; }
.stat-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 14px 0; }
.stat-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; border-top: 3px solid #708c70; }
.stat-label { display: block; color: var(--muted); font-size: 12px; }
.stat-value { font: 600 24px/1.5 'IBM Plex Mono', monospace; }
.filter-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
.filter-item { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); flex: 1 1 200px; }
.filter-item input { font: inherit; border: 1px solid #9eafa4; border-radius: 6px; padding: 9px 10px; min-height: 40px; }
.trace-rule { background: #eef4ec; border: 1px solid #cddcc9; color: #344e40; border-radius: 8px; padding: 9px 12px; font-size: 12.5px; line-height: 1.6; }
.banner { padding: 9px 12px; border-radius: 8px; font-size: 13px; }
.ok-text { color: #166534; background: #e7f6ec; border: 1px solid #b7e0c4; }
.error-text { color: #b42318; }
.pickup-list { display: flex; flex-direction: column; gap: 14px; margin-top: 14px; }
.pickup-card { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 16px; box-shadow: 0 1px 2px rgb(16 24 40 / 4%); }
.pickup-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; flex-wrap: wrap; }
.pickup-code { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: #175849; background: #e6ede7; border-radius: 6px; padding: 3px 8px; }
.pickup-title h3 { margin: 7px 0 0; font-size: 17px; }
.badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; white-space: nowrap; }
.badge-active { background: #e3edfb; color: #1d4ed8; }
.badge-warn { background: #fdf0d9; color: #9a6700; }
.badge-done { background: #e2f4e8; color: #166534; }
.badge-review { background: #e6eefc; color: #1e40af; }
.badge-dead { background: #fde8e8; color: #b42318; }
.pickup-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 8px 18px; margin: 12px 0; }
.pickup-meta dt { font-size: 12px; color: var(--muted); }
.pickup-meta dd { margin: 2px 0 0; font-size: 13.5px; line-height: 1.6; word-break: break-word; }
.pickup-meta code { background: #f1f5f2; padding: 1px 6px; border-radius: 4px; font-size: 12.5px; }
.low-reading { color: #b42318; font-size: 16px; font-family: 'IBM Plex Mono', monospace; }
.candidate-block { border-top: 1px dashed var(--border); padding-top: 12px; }
.block-title { margin: 0 0 10px; font-size: 14px; color: #344e40; }
.block-count { font-weight: 400; color: var(--muted); font-size: 12px; margin-left: 6px; }
.candidate-card { border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 10px; background: #fbfdfb; }
.candidate-card[data-status='已采纳'] { border-color: #9bd3ae; background: #f4fbf6; }
.candidate-card[data-status='待复查材料'] { border-color: #b9cdf5; background: #f6f9ff; }
.candidate-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.cand-reading { font: 700 22px/1.2 'IBM Plex Mono', monospace; }
.tone-low { color: #b42318; }
.tone-high { color: #b45309; }
.tone-ok { color: #166534; }
.cand-meta { list-style: none; margin: 8px 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 4px 14px; font-size: 12.5px; color: #42544c; }
.cand-source { grid-column: 1 / -1; color: var(--muted); }
.cand-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 10px; }
.retain-note { font-size: 12.5px; color: #1e40af; background: #e6eefc; border-radius: 6px; padding: 6px 10px; }
.no-candidate { border: 1px dashed #9eafa4; border-radius: 10px; padding: 14px; text-align: center; color: #50665e; font-size: 13.5px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
.pickup-foot { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; border-top: 1px solid #eef2ef; padding-top: 12px; }
.empty-state, .loading-state { text-align: center; color: var(--muted); padding: 30px 0; }
.offline-badge { display: inline-block; background: #f59e0b; color: #fff; padding: 5px 12px; border-radius: 12px; font-size: 12px; font-weight: 700; }
.modal-head-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.modal h3 { margin: 0; }
.modal.wide { width: min(760px, 100%); }
.modal-sub { color: var(--muted); font-size: 12.5px; line-height: 1.7; }
.modal-sub code { background: #f1f5f2; padding: 1px 6px; border-radius: 4px; }
.check-field { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; margin: 10px 0; line-height: 1.6; }
.check-field input { margin-top: 3px; }
.offline-note { background: #fdf0d9; border: 1px solid #f0d29a; color: #8a5a00; border-radius: 8px; padding: 9px 12px; font-size: 12.5px; line-height: 1.6; }
.trace-section { border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; background: #fbfdfb; }
.trace-section h4 { margin: 0 0 6px; font-size: 13.5px; color: #344e40; }
.trace-section p, .trace-section li { font-size: 13px; line-height: 1.7; }
.trace-section ul { margin: 0; padding-left: 18px; }
.warn-section { background: #fffaf0; border-color: #ecd9a8; }
.muted { color: var(--muted); }
.receipt-table { width: 100%; border-collapse: collapse; margin-top: 10px; }
.receipt-table th, .receipt-table td { border: 1px solid var(--border); padding: 8px 10px; font-size: 13px; text-align: left; vertical-align: top; }
.receipt-table th { width: 150px; background: #e6ede7; color: #344e40; white-space: nowrap; }
@media (max-width: 720px) {
  .pickup-card { padding: 12px; }
  .cand-reading { font-size: 19px; }
  .filter-item { flex-basis: 100%; }
  .receipt-table th { width: 104px; }
  .page-actions .btn { flex: 1 1 auto; }
}
</style>
