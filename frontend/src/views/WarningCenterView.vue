<template>
  <section class="warning-center" data-testid="warning-center-page">
    <header class="page-head">
      <div class="head-text">
        <h2>预警阈值 · 告警复核</h2>
        <p class="page-desc">
          水质告警保留触发时的阈值快照与最初低值读数；办理复核必须使用
          <b>样瓶复测领取单</b>上实际采纳的复采结果与正式回执，结论区分「仍待复查」与「可以结束」。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="goto-pickup" type="button" @click="router.push('/retest_pickup')">
          打开样瓶复测领取单
        </button>
        <button class="btn" data-testid="warning-refresh" type="button" @click="reload">刷新</button>
      </div>
    </header>

    <div class="tab-bar" role="tablist">
      <button
        class="tab"
        :class="{ active: tab === 'alerts' }"
        data-testid="tab-alerts"
        type="button"
        role="tab"
        :aria-selected="tab === 'alerts'"
        @click="tab = 'alerts'"
      >
        告警复核（{{ alerts.length }}）
        <span v-if="pendingAlerts" class="tab-dot" data-testid="alert-pending-count">{{ pendingAlerts }}</span>
      </button>
      <button
        class="tab"
        :class="{ active: tab === 'thresholds' }"
        data-testid="tab-thresholds"
        type="button"
        role="tab"
        :aria-selected="tab === 'thresholds'"
        @click="switchThresholds"
      >
        阈值配置（{{ thresholds.length }}）
      </button>
    </div>

    <p v-if="errorMessage" class="error-text banner" data-testid="warning-error">{{ errorMessage }}</p>
    <p v-if="notice" class="ok-text banner" data-testid="warning-notice">{{ notice }}</p>

    <!-- ═══════════ 告警复核 ═══════════ -->
    <div v-if="tab === 'alerts'" data-testid="alerts-panel">
      <div class="alert-list">
        <article
          v-for="a in alerts"
          :key="a.id"
          class="alert-card"
          :data-testid="`alert-card-${a.id}`"
          :data-alert-no="raw(a, '告警编号')"
          :data-status="String(a.status)"
        >
          <header class="alert-head">
            <div>
              <span class="alert-no" data-testid="alert-no">{{ raw(a, '告警编号') }}</span>
              <h3>{{ raw(a, '监测指标') }} · {{ raw(a, '告警等级') || '低值告警' }}</h3>
            </div>
            <span class="badge" :class="alertBadgeClass(String(a.status))" data-testid="alert-status">
              {{ a.status }}
            </span>
          </header>

          <div class="alert-snapshot" data-testid="alert-original">
            <div class="snap-main">
              <span class="snap-label">最初低值读数（告警触发值）</span>
              <strong class="original-value" data-testid="alert-original-reading">{{ raw(a, '原始读数') }}</strong>
              <span class="snap-time">{{ raw(a, '告警时间') }}</span>
            </div>
            <div class="snap-threshold">
              <span class="snap-label">告警时阈值快照（事后调整不改写）</span>
              <span class="threshold-chip" data-testid="alert-threshold-snapshot">
                {{ raw(a, '阈值编号') }} {{ raw(a, '阈值版本') }}：
                下限 {{ raw(a, '阈值下限') }} / 上限 {{ raw(a, '阈值上限') }}
              </span>
            </div>
          </div>

          <dl class="alert-meta">
            <div><dt>河段 / 点位</dt><dd>{{ raw(a, '河段') }} ｜ {{ raw(a, '采样点') }}</dd></div>
            <div><dt>原登记编号 / 样瓶</dt><dd><code>{{ raw(a, '原登记编号') }}</code> ｜ {{ raw(a, '样瓶编号') }}</dd></div>
            <div><dt>关联领取单</dt><dd>
              <button class="link" :data-testid="`alert-goto-pickup-${a.id}`" type="button"
                @click="router.push('/retest_pickup')">
                {{ raw(a, '关联领取单编号') }}
              </button>
            </dd></div>
          </dl>

          <!-- 已复核：回查采纳结果 -->
          <div v-if="raw(a, '复核结论')" class="review-result" data-testid="review-result">
            <h4>复核档案</h4>
            <p class="review-conclusion">
              本次结论：
              <span class="badge" :class="raw(a, '复核结论') === '可以结束' ? 'badge-done' : 'badge-warn'"
                data-testid="alert-conclusion">
                {{ raw(a, '复核结论') }}
              </span>
            </p>
            <ul class="review-fields">
              <li>实际采纳读数：<b data-testid="alert-adopted-reading">{{ raw(a, '采纳读数') }}</b></li>
              <li>复测人：<b data-testid="alert-retest-person">{{ raw(a, '复测人') }}</b>（{{ raw(a, '复测时间') }}）</li>
              <li>正式回执：
                <button class="link" :data-testid="`alert-view-receipt-${a.id}`" type="button" @click="openArchive(a)">
                  {{ raw(a, '正式回执编号') }}
                </button>
              </li>
              <li>复核人：{{ raw(a, '复核人') }} ｜ 复核时间：{{ raw(a, '复核时间') }}</li>
              <li v-if="raw(a, '复核备注')">复核备注：{{ raw(a, '复核备注') }}</li>
            </ul>
            <div class="alert-actions">
              <button class="btn" :data-testid="`view-review-${a.id}`" type="button" @click="openArchive(a)">
                回查对照档案（原始低值 / 复测人 / 另一候选）
              </button>
            </div>
          </div>

          <!-- 待复核：办理入口 -->
          <div v-else class="alert-pending-actions">
            <button
              class="btn primary"
              :data-testid="`review-alert-${a.id}`"
              type="button"
              @click="openReview(a)"
            >
              使用样瓶复测领取单办理告警复核
            </button>
            <span class="hint-inline">将在弹窗中选择实际采纳的复采结果并登记结论。</span>
          </div>
        </article>
      </div>
      <p v-if="!loadingAlerts && !alerts.length" class="empty-state" data-testid="alerts-empty">暂无水质告警。</p>
    </div>

    <!-- ═══════════ 阈值配置 ═══════════ -->
    <div v-if="tab === 'thresholds'" data-testid="thresholds-panel">
      <div class="threshold-toolbar">
        <button class="btn primary" data-testid="open-create-threshold" type="button" @click="openCreateThreshold">
          登记新阈值配置
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportThresholds">
          导出阈值清单
        </button>
        <span class="hint-inline">调整阈值会保留调整历史；已办告警仍按告警时快照对照。</span>
      </div>
      <div class="table-scroll">
        <table class="data-table" data-testid="threshold-table">
          <thead>
            <tr>
              <th>监测指标</th><th>预警上限</th><th>预警下限</th><th>接收人员</th>
              <th>登记编号</th><th>版本</th><th>状态</th><th>调整历史</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="t in thresholds" :key="t.id" :data-testid="`threshold-row-${t.id}`">
              <td>{{ raw(t, '监测指标') }}</td>
              <td>{{ raw(t, '预警上限') }}</td>
              <td>{{ raw(t, '预警下限') }}</td>
              <td>{{ raw(t, '接收人员') }}</td>
              <td>{{ raw(t, '登记编号') }}</td>
              <td>{{ raw(t, '生效版本') }}</td>
              <td>{{ t.status }}</td>
              <td data-testid="threshold-history-count">{{ historyOf(t).length }} 次</td>
              <td class="row-actions">
                <button class="link" :data-testid="`adjust-threshold-${t.id}`" type="button" @click="openAdjust(t)">
                  调整阈值
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ═══════════ 复核办理弹窗 ═══════════ -->
    <div v-if="reviewAlert" class="modal-backdrop" data-testid="review-modal" @click.self="closeReview">
      <div class="modal wide" data-testid="review-dialog">
        <div class="modal-head-row">
          <h3>办理告警复核 · {{ raw(reviewAlert, '告警编号') }}</h3>
          <button class="btn ghost" data-testid="review-cancel-x" type="button" @click="closeReview">关闭</button>
        </div>

        <p class="modal-sub">
          最初低值 <b class="error-text">{{ raw(reviewAlert, '原始读数') }}</b>（{{ raw(reviewAlert, '监测指标') }}）
          ｜ 阈值快照 {{ raw(reviewAlert, '阈值编号') }} {{ raw(reviewAlert, '阈值版本') }}：
          {{ raw(reviewAlert, '阈值下限') }} ~ {{ raw(reviewAlert, '阈值上限') }}
        </p>

        <div v-if="reviewLoading" class="loading-state" data-testid="review-loading">正在读取领取单复测材料…</div>

        <template v-else-if="reviewWorkflow">
          <!-- 无候选：08 情形，明确阻断 -->
          <div v-if="!reviewWorkflow.candidates.length && !adoptedCandidate" class="blocked-panel" data-testid="review-blocked">
            <h4>该瓶还没有复测结果，不能办理复核</h4>
            <p>
              领取单 {{ raw(reviewWorkflow.pickup, '登记编号') }}（{{ raw(reviewWorkflow.pickup, '样瓶编号') }}）
              尚未回传任何复测读数。08 瓶仍可去现场复采；<b>不能让 08 随 07 一起完成</b>。
            </p>
            <button class="btn primary" data-testid="review-goto-pickup" type="button"
              @click="goPickupFromReview">
              前往样瓶复测领取单登记现场复采
            </button>
          </div>

          <template v-else>
            <!-- 已采纳：展示正式结果 -->
            <div v-if="adoptedCandidate" class="adopted-panel" data-testid="review-adopted">
              <h4>本瓶已采纳的正式复测</h4>
              <p>
                采纳读数 <b data-testid="review-adopted-reading">{{ raw(adoptedCandidate, '复测读数') }}</b>
                ｜ 复测人 <b data-testid="review-adopted-person">{{ raw(adoptedCandidate, '复测人') }}</b>
                ｜ {{ raw(adoptedCandidate, '复测时间') }}
              </p>
              <p>正式回执：<b data-testid="review-adopted-receipt">{{ raw(adoptedCandidate, '正式回执编号') }}</b>
                （唯一正式复测，不能改采其他候选）</p>
            </div>

            <!-- 未采纳：选择本次实际采用的候选 -->
            <div v-else class="candidate-pick" data-testid="review-candidate-pick">
              <h4>选择本次实际采用的复采结果（采纳后签发唯一正式回执）</h4>
              <label
                v-for="c in reviewWorkflow.candidates"
                :key="c.id"
                class="candidate-radio"
                :class="{ selected: selectedCandidateId === c.id }"
                :data-testid="`review-candidate-option-${c.id}`"
              >
                <input
                  v-model="selectedCandidateId"
                  type="radio"
                  name="adopt-candidate"
                  :value="c.id"
                  :data-testid="`review-candidate-radio-${c.id}`"
                  @change="onCandidateChange(c)"
                />
                <span class="radio-body">
                  <span class="radio-reading" :class="readingTone(c, reviewAlert)">{{ raw(c, '复测读数') }}</span>
                  <span class="radio-meta">
                    {{ raw(c, '复测人') }} ｜ {{ raw(c, '复测时间') }} ｜ 第{{ raw(c, '到达序号') }}个到达
                    ｜ {{ raw(c, '来源说明') }}
                  </span>
                  <span class="radio-suggest" :data-testid="`candidate-suggest-${c.id}`">
                    按告警时阈值快照判定：{{ suggestFor(c, reviewAlert) || '无法判定' }}
                  </span>
                </span>
              </label>
            </div>

            <fieldset class="conclusion-field" data-testid="review-conclusion-field">
              <legend>本次复核结论</legend>
              <label class="conclusion-option" :class="{ selected: conclusion === '仍待复查' }">
                <input v-model="conclusion" type="radio" name="conclusion" value="仍待复查" data-testid="conclusion-pending" />
                <span><b>仍待复查</b>：采纳结果仍异常或需继续跟踪，告警保持待复查</span>
              </label>
              <label class="conclusion-option" :class="{ selected: conclusion === '可以结束' }">
                <input v-model="conclusion" type="radio" name="conclusion" value="可以结束" data-testid="conclusion-close" />
                <span><b>可以结束</b>：采纳结果回到阈值区间，本次告警办结</span>
              </label>
            </fieldset>

            <label class="create-field">
              <span>复核人</span>
              <input v-model="reviewer" data-testid="reviewer-name" />
            </label>
            <label class="create-field">
              <span>复核备注</span>
              <input v-model="remark" data-testid="review-remark" placeholder="如 低读数仍低于快照下限，保留高读数候选继续复查" />
            </label>

            <p v-if="reviewError" class="error-text" data-testid="review-error">{{ reviewError }}</p>
            <div class="page-actions">
              <button class="btn" type="button" data-testid="review-cancel" @click="closeReview">取消</button>
              <button
                class="btn primary"
                data-testid="submit-review"
                type="button"
                :disabled="submittingReview || (!adoptedCandidate && selectedCandidateId === null)"
                @click="submitReview"
              >
                {{ submittingReview ? '办理中…' : '提交告警复核' }}
              </button>
            </div>
          </template>
        </template>
      </div>
    </div>

    <!-- ═══════════ 复核档案弹窗 ═══════════ -->
    <div v-if="archiveAlert" class="modal-backdrop" data-testid="archive-modal" @click.self="archiveAlert = null">
      <div class="modal wide" data-testid="archive-dialog">
        <div class="modal-head-row">
          <h3>告警回查档案 · {{ raw(archiveAlert, '告警编号') }}</h3>
          <button class="btn ghost" data-testid="archive-close" type="button" @click="archiveAlert = null">关闭</button>
        </div>
        <div v-if="archiveWorkflow" class="archive-body" data-testid="archive-body">
          <section class="archive-block">
            <h4>最初低值读数与告警阈值快照</h4>
            <p>
              {{ raw(archiveAlert, '监测指标') }} 最初读数
              <b class="error-text" data-testid="archive-original-reading">{{ raw(archiveAlert, '原始读数') }}</b>
              （{{ raw(archiveAlert, '告警时间') }}）；
              告警时阈值 {{ raw(archiveAlert, '阈值编号') }} {{ raw(archiveAlert, '阈值版本') }}
              下限 {{ raw(archiveAlert, '阈值下限') }} / 上限 {{ raw(archiveAlert, '阈值上限') }}。
              之后阈值调整为 {{ currentThresholdText }}，本档案仍保留告警时快照。
            </p>
          </section>
          <section class="archive-block">
            <h4>实际采纳的复采结果与正式回执</h4>
            <p>
              采纳 <b data-testid="archive-adopted-reading">{{ raw(archiveAlert, '采纳读数') }}</b>
              ，复测人 <b data-testid="archive-retest-person">{{ raw(archiveAlert, '复测人') }}</b>
              ，复测时间 {{ raw(archiveAlert, '复测时间') }}；
              正式回执 <b data-testid="archive-receipt-no">{{ raw(archiveAlert, '正式回执编号') }}</b>
              <template v-if="archiveReceipt">
                （签发人 {{ raw(archiveReceipt, '签发人') }} / {{ raw(archiveReceipt, '签发时间') }}，
                采样 {{ raw(archiveReceipt, '采样要求核验') }}、{{ raw(archiveReceipt, '时限核验') }}）
              </template>
            </p>
            <p>复核结论：<b data-testid="archive-conclusion">{{ raw(archiveAlert, '复核结论') }}</b>
              （{{ raw(archiveAlert, '复核人') }} @ {{ raw(archiveAlert, '复核时间') }}）
              <template v-if="raw(archiveAlert, '复核备注')">；备注：{{ raw(archiveAlert, '复核备注') }}</template>
            </p>
          </section>
          <section class="archive-block">
            <h4>同瓶全部有效候选（含保留的待复查材料）</h4>
            <ul class="archive-candidates" data-testid="archive-candidates">
              <li v-for="c in archiveWorkflow.candidates" :key="c.id" :data-testid="`archive-candidate-${c.id}`">
                第{{ raw(c, '到达序号') }}个到达：{{ raw(c, '复测读数') }} ｜ {{ raw(c, '复测人') }}
                ｜ <span class="badge" :class="candidateBadgeClass(String(c.status))">{{ c.status }}</span>
                <template v-if="raw(c, '正式回执编号')"> ｜ 回执 {{ raw(c, '正式回执编号') }}</template>
                <template v-if="raw(c, '保留说明')"> ｜ {{ raw(c, '保留说明') }}</template>
              </li>
            </ul>
          </section>
        </div>
        <p v-else class="loading-state">正在加载档案…</p>
      </div>
    </div>

    <!-- ═══════════ 调整阈值弹窗 ═══════════ -->
    <div v-if="adjustTarget" class="modal-backdrop" data-testid="adjust-modal" @click.self="adjustTarget = null">
      <form class="modal" data-testid="adjust-form" @submit.prevent="submitAdjust">
        <div class="modal-head-row">
          <h3>调整阈值 · {{ raw(adjustTarget, '登记编号') }}</h3>
          <button class="btn ghost" type="button" @click="adjustTarget = null">关闭</button>
        </div>
        <p class="modal-sub">调整后生成新版本与历史记录；已办告警的阈值快照不变。</p>
        <label class="create-field"><span>监测指标</span><input v-model="adjustForm.监测指标" data-testid="adjust-指标" required /></label>
        <div class="form-grid-2">
          <label class="create-field"><span>预警上限</span><input v-model="adjustForm.预警上限" data-testid="adjust-上限" required /></label>
          <label class="create-field"><span>预警下限</span><input v-model="adjustForm.预警下限" data-testid="adjust-下限" required /></label>
        </div>
        <div class="form-grid-2">
          <label class="create-field"><span>生效版本</span><input v-model="adjustForm.生效版本" data-testid="adjust-版本" /></label>
          <label class="create-field"><span>调整人</span><input v-model="adjustForm.负责人" data-testid="adjust-负责人" /></label>
        </div>
        <label class="create-field"><span>调整说明</span><input v-model="adjustForm.调整说明" data-testid="adjust-说明" /></label>
        <div v-if="adjustHistory.length" class="history-box" data-testid="adjust-history">
          <h4>调整历史（{{ adjustHistory.length }}）</h4>
          <ul>
            <li v-for="(h, i) in adjustHistory" :key="i">
              {{ h['调整时间'] }} {{ h['调整人'] }}：
              {{ (h['调整前'] as Record<string, string>)?.['预警下限'] }}→
              {{ (h['调整后'] as Record<string, string>)?.['预警下限'] }}
              （{{ (h['调整后'] as Record<string, string>)?.['生效版本'] }}）
              <template v-if="h['调整说明']">；{{ h['调整说明'] }}</template>
            </li>
          </ul>
        </div>
        <p v-if="adjustError" class="error-text" data-testid="adjust-error">{{ adjustError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="adjustTarget = null">取消</button>
          <button class="btn primary" data-testid="submit-adjust" type="submit" :disabled="adjusting">
            {{ adjusting ? '提交中…' : '确认调整' }}
          </button>
        </div>
      </form>
    </div>

    <!-- ═══════════ 登记阈值弹窗 ═══════════ -->
    <div v-if="showCreateThreshold" class="modal-backdrop" data-testid="create-threshold-modal" @click.self="showCreateThreshold = false">
      <form class="modal" data-testid="create-threshold-form" @submit.prevent="submitCreateThreshold">
        <h3>登记阈值配置</h3>
        <label class="create-field"><span>监测指标</span><input v-model="createForm.监测指标" data-testid="create-threshold-指标" required /></label>
        <div class="form-grid-2">
          <label class="create-field"><span>预警上限</span><input v-model="createForm.预警上限" data-testid="create-threshold-上限" required /></label>
          <label class="create-field"><span>预警下限</span><input v-model="createForm.预警下限" data-testid="create-threshold-下限" required /></label>
        </div>
        <label class="create-field"><span>接收人员</span><input v-model="createForm.接收人员" data-testid="create-threshold-接收" /></label>
        <label class="create-field"><span>登记编号</span><input v-model="createForm.登记编号" data-testid="create-threshold-编号" placeholder="WARN-0005" /></label>
        <label class="create-field"><span>负责人</span><input v-model="createForm.负责人" data-testid="create-threshold-负责人" /></label>
        <label class="create-field"><span>生效版本</span><input v-model="createForm.生效版本" data-testid="create-threshold-版本" /></label>
        <label class="create-field"><span>备注说明</span><input v-model="createForm.备注说明" data-testid="create-threshold-备注" /></label>
        <p v-if="createError" class="error-text" data-testid="create-threshold-error">{{ createError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreateThreshold = false">取消</button>
          <button class="btn primary" data-testid="submit-create-threshold" type="submit" :disabled="creatingThreshold">
            {{ creatingThreshold ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import {
  adjustWarningThreshold,
  createEntry,
  downloadEntries,
  getRetestWorkflow,
  listEntries,
  reviewWaterAlert,
  type RetestWorkflow,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const route = useRoute()
const router = useRouter()

type TabKey = 'alerts' | 'thresholds'
const tab = ref<TabKey>('alerts')

const alerts = ref<EntryRow[]>([])
const thresholds = ref<EntryRow[]>([])
const loadingAlerts = ref(false)
const errorMessage = ref('')
const notice = ref('')
let noticeTimer: ReturnType<typeof setTimeout> | null = null

// 复核弹窗状态
const reviewAlert = ref<EntryRow | null>(null)
const reviewWorkflow = ref<RetestWorkflow | null>(null)
const reviewLoading = ref(false)
const selectedCandidateId = ref<number | null>(null)
const conclusion = ref('仍待复查')
const reviewer = ref('王河长')
const remark = ref('')
const reviewError = ref('')
const submittingReview = ref(false)

// 档案弹窗
const archiveAlert = ref<EntryRow | null>(null)
const archiveWorkflow = ref<RetestWorkflow | null>(null)

// 阈值调整/登记
const adjustTarget = ref<EntryRow | null>(null)
const adjusting = ref(false)
const adjustError = ref('')
const adjustForm = ref<Record<string, string>>({})
const showCreateThreshold = ref(false)
const creatingThreshold = ref(false)
const createError = ref('')
const createForm = ref<Record<string, string>>({})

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

const pendingAlerts = computed(() => alerts.value.filter((a) => String(a.status) === '待复核').length)

function alertBadgeClass(status: string): string {
  if (status === '已结束') return 'badge-done'
  if (status === '待复查') return 'badge-warn'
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

function readingTone(candidate: EntryRow, alert: EntryRow): string {
  const value = Number(candidate['复测值'] ?? parseNumberText(raw(candidate, '复测读数')))
  if (!Number.isFinite(value)) return ''
  const low = parseNumberText(raw(alert, '阈值下限'))
  const high = parseNumberText(raw(alert, '阈值上限'))
  if (low !== null && value < low) return 'tone-low'
  if (high !== null && value > high) return 'tone-high'
  return 'tone-ok'
}

function suggestFor(candidate: EntryRow, alert: EntryRow): string {
  const tone = readingTone(candidate, alert)
  if (tone === 'tone-low' || tone === 'tone-high') return '仍待复查（读数超出快照区间）'
  if (tone === 'tone-ok') return '可以结束（读数回到快照区间）'
  return ''
}

const adoptedCandidate = computed<EntryRow | null>(() => {
  const wf = reviewWorkflow.value
  if (!wf) return null
  return wf.candidates.find((c) => String(c.status) === '已采纳') ?? null
})

const archiveReceipt = computed<EntryRow | null>(() => {
  const wf = archiveWorkflow.value
  if (!wf || !archiveAlert.value) return null
  const no = raw(archiveAlert.value, '正式回执编号')
  return wf.receipts.find((r) => raw(r, '回执编号') === no) ?? null
})

const currentThresholdText = computed(() => {
  const snapshotNo = raw(archiveAlert.value, '阈值编号')
  const current = thresholds.value.find((t) => raw(t, '登记编号') === snapshotNo)
  if (!current) return '—'
  return `${raw(current, '登记编号')} ${raw(current, '生效版本')}（下限 ${raw(current, '预警下限')} / 上限 ${raw(current, '预警上限')}）`
})

function historyOf(row: EntryRow | null | undefined): unknown[] {
  const value = (row as unknown as Record<string, unknown> | null | undefined)?.['阈值调整历史']
  return Array.isArray(value) ? value : []
}

const adjustHistory = computed<Record<string, unknown>[]>(() => historyOf(adjustTarget.value) as Record<string, unknown>[])

async function loadAlerts(): Promise<void> {
  loadingAlerts.value = true
  try {
    const page = await listEntries('water_alert')
    alerts.value = page.items.sort((a, b) => Number(a.id) - Number(b.id))
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '告警读取失败'
  } finally {
    loadingAlerts.value = false
  }
}

async function loadThresholds(): Promise<void> {
  try {
    const page = await listEntries('warning')
    thresholds.value = page.items
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '阈值读取失败'
  }
}

async function exportThresholds(): Promise<void> {
  errorMessage.value = ''
  try {
    await downloadEntries('warning')
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

async function reload(): Promise<void> {
  await Promise.all([loadAlerts(), loadThresholds()])
}

async function switchThresholds(): Promise<void> {
  tab.value = 'thresholds'
  if (!thresholds.value.length) await loadThresholds()
}

async function openReview(a: EntryRow): Promise<void> {
  reviewAlert.value = a
  reviewWorkflow.value = null
  reviewError.value = ''
  selectedCandidateId.value = null
  conclusion.value = '仍待复查'
  reviewer.value = '王河长'
  remark.value = ''
  reviewLoading.value = true
  try {
    const pickupId = Number(a['领取单id'] ?? 0)
    const wf = await getRetestWorkflow(pickupId)
    reviewWorkflow.value = wf
    const adopted = wf.candidates.find((c) => String(c.status) === '已采纳')
    if (adopted) {
      selectedCandidateId.value = Number(adopted.id)
      conclusion.value = wf.suggested_conclusion === '可以结束' ? '可以结束' : '仍待复查'
    } else if (wf.candidates.length) {
      const first = wf.candidates[0]
      selectedCandidateId.value = Number(first.id)
      const suggestion = suggestFor(first, a)
      if (suggestion.startsWith('可以结束')) conclusion.value = '可以结束'
    }
  } catch (error) {
    reviewError.value = error instanceof Error ? error.message : '复测材料读取失败'
  } finally {
    reviewLoading.value = false
  }
}

function closeReview(): void {
  reviewAlert.value = null
  reviewWorkflow.value = null
  reviewError.value = ''
}

function onCandidateChange(c: EntryRow): void {
  if (!reviewAlert.value) return
  const suggestion = suggestFor(c, reviewAlert.value)
  if (suggestion.startsWith('可以结束')) conclusion.value = '可以结束'
  else if (suggestion.startsWith('仍待复查')) conclusion.value = '仍待复查'
}

function goPickupFromReview(): void {
  closeReview()
  void router.push('/retest_pickup')
}

async function submitReview(): Promise<void> {
  if (!reviewAlert.value) return
  if (!adoptedCandidate.value && selectedCandidateId.value === null) {
    reviewError.value = '请选择本次实际采用的复测候选'
    return
  }
  submittingReview.value = true
  reviewError.value = ''
  try {
    const result = await reviewWaterAlert(Number(reviewAlert.value.id), {
      conclusion: conclusion.value,
      candidate_id: adoptedCandidate.value ? undefined : selectedCandidateId.value ?? undefined,
      reviewer: reviewer.value.trim() || '王河长',
      remark: remark.value.trim(),
    })
    if (!result.ok) throw new Error(result.message)
    closeReview()
    showNotice(result.message || '告警复核已办理')
    await loadAlerts()
  } catch (error) {
    reviewError.value = error instanceof Error ? error.message : '复核提交失败'
  } finally {
    submittingReview.value = false
  }
}

async function openArchive(a: EntryRow): Promise<void> {
  archiveAlert.value = a
  archiveWorkflow.value = null
  try {
    archiveWorkflow.value = await getRetestWorkflow(Number(a['领取单id'] ?? 0))
    // 用最新告警行刷新档案头部
    const fresh = alerts.value.find((x) => Number(x.id) === Number(a.id))
    if (fresh) archiveAlert.value = fresh
  } catch {
    archiveWorkflow.value = null
  }
}

function openAdjust(t: EntryRow): void {
  adjustTarget.value = t
  adjustError.value = ''
  adjustForm.value = {
    监测指标: raw(t, '监测指标'),
    预警上限: raw(t, '预警上限'),
    预警下限: raw(t, '预警下限'),
    生效版本: raw(t, '生效版本') === '—' ? 'v1.1' : raw(t, '生效版本'),
    负责人: raw(t, '负责人') || '王河长',
    调整说明: '',
  }
}

async function submitAdjust(): Promise<void> {
  if (!adjustTarget.value) return
  adjusting.value = true
  adjustError.value = ''
  try {
    const result = await adjustWarningThreshold(Number(adjustTarget.value.id), { ...adjustForm.value })
    if (!result.ok) throw new Error(result.message)
    adjustTarget.value = null
    showNotice(result.message)
    await loadThresholds()
  } catch (error) {
    adjustError.value = error instanceof Error ? error.message : '阈值调整失败'
  } finally {
    adjusting.value = false
  }
}

function openCreateThreshold(): void {
  createError.value = ''
  createForm.value = {
    监测指标: '溶解氧', 预警上限: '12.0mg/L', 预警下限: '5.0mg/L',
    接收人员: '张巡护、李监测', 登记编号: `WARN-${String(thresholds.value.length + 1).padStart(4, '0')}`,
    负责人: '王河长', 生效版本: 'v1.0', 备注说明: '',
  }
  showCreateThreshold.value = true
}

async function submitCreateThreshold(): Promise<void> {
  creatingThreshold.value = true
  createError.value = ''
  try {
    const result = await createEntry('warning', { ...createForm.value })
    if (!result.ok) throw new Error(result.message)
    showCreateThreshold.value = false
    showNotice('阈值配置已登记')
    await loadThresholds()
  } catch (error) {
    createError.value = error instanceof Error ? error.message : '阈值登记失败'
  } finally {
    creatingThreshold.value = false
  }
}

onMounted(async () => {
  await reload()
  const alertQuery = String(route.query.alert ?? '')
  if (alertQuery) {
    const target = alerts.value.find((a) => String(a.id) === alertQuery)
    if (target) {
      if (String(target.status) === '待复核') await openReview(target)
      else await openArchive(target)
    }
  }
})
</script>

<style scoped>
.warning-center { max-width: 1080px; margin: 0 auto; }
.head-text { min-width: 0; }
.page-desc { max-width: 780px; line-height: 1.7; }
.tab-bar { display: flex; gap: 8px; margin: 16px 0; border-bottom: 2px solid var(--border); flex-wrap: wrap; }
.tab { border: 1px solid var(--border); border-bottom: none; background: #eef2ef; border-radius: 10px 10px 0 0; padding: 10px 18px; font-size: 14px; cursor: pointer; min-height: 42px; }
.tab.active { background: #fff; color: #175849; font-weight: 700; box-shadow: 0 -2px 0 #175849 inset; }
.tab-dot { display: inline-block; margin-left: 6px; background: #b42318; color: #fff; border-radius: 999px; font-size: 11px; padding: 1px 7px; }
.banner { padding: 9px 12px; border-radius: 8px; font-size: 13px; }
.ok-text { color: #166534; background: #e7f6ec; border: 1px solid #b7e0c4; }
.error-text { color: #b42318; }
.alert-list { display: flex; flex-direction: column; gap: 14px; }
.alert-card { background: #fff; border: 1px solid var(--border); border-radius: 12px; padding: 16px; }
.alert-card[data-status='待复核'] { border-left: 4px solid #d97706; }
.alert-card[data-status='待复查'] { border-left: 4px solid #1d4ed8; }
.alert-card[data-status='已结束'] { border-left: 4px solid #16a34a; }
.alert-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; flex-wrap: wrap; }
.alert-no { font-family: 'IBM Plex Mono', monospace; font-size: 12px; color: #175849; background: #e6ede7; border-radius: 6px; padding: 3px 8px; }
.alert-head h3 { margin: 7px 0 0; font-size: 17px; }
.badge { display: inline-block; padding: 4px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; white-space: nowrap; }
.badge-active { background: #fdf0d9; color: #9a6700; }
.badge-warn { background: #e3edfb; color: #1d4ed8; }
.badge-done { background: #e2f4e8; color: #166534; }
.badge-review { background: #e6eefc; color: #1e40af; }
.alert-snapshot { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 10px; margin: 12px 0; background: #f7faf8; border: 1px solid #e3ebe5; border-radius: 10px; padding: 12px; }
.snap-label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
.original-value { font: 700 26px/1.2 'IBM Plex Mono', monospace; color: #b42318; margin-right: 8px; }
.snap-time { font-size: 12px; color: var(--muted); }
.threshold-chip { display: inline-block; background: #fff; border: 1px dashed #9eafa4; border-radius: 6px; padding: 5px 9px; font-size: 12.5px; }
.alert-meta { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 8px 18px; margin: 0 0 10px; }
.alert-meta dt { font-size: 12px; color: var(--muted); }
.alert-meta dd { margin: 2px 0 0; font-size: 13.5px; }
.alert-meta code { background: #f1f5f2; padding: 1px 6px; border-radius: 4px; font-size: 12.5px; }
.alert-pending-actions, .alert-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 8px; }
.hint-inline { font-size: 12.5px; color: var(--muted); }
.review-result { border-top: 1px dashed var(--border); padding-top: 12px; margin-top: 6px; }
.review-result h4, .archive-block h4, .candidate-pick h4, .blocked-panel h4, .adopted-panel h4, .history-box h4 { margin: 0 0 8px; font-size: 14px; color: #344e40; }
.review-conclusion { margin: 4px 0 8px; font-size: 14px; }
.review-fields { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 5px 16px; font-size: 13px; }
.threshold-toolbar { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.modal-head-row { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.modal h3 { margin: 0; }
.modal.wide { width: min(760px, 100%); }
.modal-sub { color: var(--muted); font-size: 12.5px; line-height: 1.7; }
.form-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.create-field { display: block; margin-bottom: 10px; }
.create-field span { display: block; color: var(--muted); font-size: 12px; margin-bottom: 4px; }
.create-field input, .create-field select { width: 100%; box-sizing: border-box; border: 1px solid #9eafa4; border-radius: 6px; padding: 9px; font: inherit; min-height: 40px; }
.loading-state, .empty-state { text-align: center; color: var(--muted); padding: 26px 0; }
.blocked-panel { border: 1px solid #f0d29a; background: #fffaf0; border-radius: 10px; padding: 16px; }
.blocked-panel p { font-size: 13.5px; line-height: 1.7; }
.adopted-panel { border: 1px solid #9bd3ae; background: #f4fbf6; border-radius: 10px; padding: 14px; margin-bottom: 14px; font-size: 13.5px; line-height: 1.8; }
.candidate-pick { margin-bottom: 14px; }
.candidate-radio { display: flex; gap: 10px; align-items: flex-start; border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-bottom: 8px; cursor: pointer; background: #fbfdfb; }
.candidate-radio.selected { border-color: #175849; box-shadow: 0 0 0 2px rgb(23 88 73 / 12%); }
.candidate-radio input { margin-top: 5px; }
.radio-body { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.radio-reading { font: 700 19px/1.2 'IBM Plex Mono', monospace; }
.tone-low { color: #b42318; }
.tone-high { color: #b45309; }
.tone-ok { color: #166534; }
.radio-meta { font-size: 12.5px; color: #42544c; line-height: 1.6; }
.radio-suggest { font-size: 12px; color: var(--muted); }
.conclusion-field { border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin: 0 0 12px; }
.conclusion-field legend { font-size: 13px; font-weight: 700; color: #344e40; padding: 0 6px; }
.conclusion-option { display: flex; gap: 9px; align-items: flex-start; padding: 9px 10px; border-radius: 8px; cursor: pointer; font-size: 13.5px; line-height: 1.6; }
.conclusion-option.selected { background: #eef4ec; }
.conclusion-option input { margin-top: 4px; }
.history-box { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; margin: 6px 0 10px; background: #f7faf8; }
.history-box ul { margin: 0; padding-left: 18px; font-size: 12.5px; line-height: 1.8; color: #42544c; }
.archive-block { border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; margin-bottom: 10px; background: #fbfdfb; }
.archive-block p, .archive-candidates li { font-size: 13px; line-height: 1.8; }
.archive-candidates { list-style: none; margin: 0; padding: 0; }
.archive-candidates li { padding: 4px 0; border-bottom: 1px dashed #e3ebe5; }
.offline-badge { display: inline-block; background: #f59e0b; color: #fff; padding: 4px 10px; border-radius: 12px; font-size: 12px; font-weight: 600; }
@media (max-width: 720px) {
  .alert-card { padding: 12px; }
  .form-grid-2 { grid-template-columns: 1fr; }
  .page-actions .btn { flex: 1 1 auto; }
  .tab { padding: 9px 12px; font-size: 13px; }
}
</style>
