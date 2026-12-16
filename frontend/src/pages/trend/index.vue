<template>
  <view class="qyd-page">
    <AuthGateCard v-if="!sessionState.user" @authenticated="loadAll" />

    <view v-else>
      <view class="qyd-card">
        <view class="qyd-title">统计区间</view>
        <view class="qyd-chip-group">
          <view
            class="qyd-chip"
            :class="{ 'qyd-chip--active': rangeMode === '7d' }"
            @click="applyPresetRange('7d')"
          >
            近 7 天
          </view>
          <view
            class="qyd-chip"
            :class="{ 'qyd-chip--active': rangeMode === '30d' }"
            @click="applyPresetRange('30d')"
          >
            近 30 天
          </view>
          <view
            class="qyd-chip"
            :class="{ 'qyd-chip--active': rangeMode === 'custom' }"
            @click="rangeMode = 'custom'"
          >
            自定义
          </view>
        </view>

        <view v-if="rangeMode === 'custom'" class="qyd-row" style="margin-top: 10px">
          <picker mode="date" :value="fromDate" :end="toDate" @change="onFromChange">
            <view class="qyd-chip">开始：{{ fromDate }}</view>
          </picker>
          <picker mode="date" :value="toDate" :end="todayHk" @change="onToChange">
            <view class="qyd-chip">结束：{{ toDate }}</view>
          </picker>
          <button class="qyd-btn qyd-btn--secondary" @click="loadStats">查看</button>
        </view>
      </view>

      <view v-if="stats" class="qyd-card">
        <view class="qyd-row" style="margin-bottom: 10px">
          <view class="qyd-row-inline">
            <image src="/static/icons/action-trend.png" class="qyd-icon-md" />
            <view class="qyd-title" style="margin-bottom: 0">体重趋势观察</view>
          </view>
          <text
            v-if="stats.goals_enabled && stats.active_goal"
            class="qyd-muted"
            @click="showGoalLine = !showGoalLine"
          >
            {{ showGoalLine ? '隐藏目标线' : '显示目标线' }}
          </text>
        </view>

        <WeightTrendChart
          :points="stats.points"
          :goal-weight-kg="stats.active_goal ? stats.active_goal.target_weight_kg : null"
          :show-goal-line="Boolean(stats.goals_enabled && showGoalLine)"
        />

        <view class="metric-grid">
          <view class="metric-box">
            <view class="qyd-muted">实际称重样本</view>
            <view class="metric-value">{{ stats.weight_sample_count }} 次</view>
          </view>
          <view class="metric-box">
            <view class="qyd-muted">区间实际均值</view>
            <view class="metric-value">
              {{ stats.average_weight_kg ? `${stats.average_weight_kg} kg` : '暂无数据' }}
            </view>
          </view>
          <view class="metric-box metric-box--wide">
            <view class="qyd-muted">期间变化（首末实际测量）</view>
            <view v-if="stats.period_change" class="metric-value">
              {{ stats.period_change.delta_kg }} kg
              <text class="qyd-muted" style="font-weight: 400">
                （{{ stats.period_change.start_date }} {{ stats.period_change.start_weight_kg }} →
                {{ stats.period_change.end_date }} {{ stats.period_change.end_weight_kg }}）
              </text>
            </view>
            <view v-else class="qyd-muted" style="margin-top: 4px">
              区间内不足两次实际称重，暂不计算变化。
            </view>
          </view>
        </view>
      </view>

      <!-- Adult-only optional weight goal management -->
      <view v-if="goalsBundle && goalsBundle.goals_enabled" class="qyd-card">
        <view class="qyd-title">体重目标（成年用户可选）</view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          可以随时调整、暂停或取消，也可以完全不设目标；日期非必填，不使用倒数施压。
        </view>

        <ConflictBanner :message="goalConflict" @reload="loadGoals" />

        <view v-if="goalsBundle.active_goal" class="goal-active">
          <view class="qyd-row">
            <view style="font-size: 18px; font-weight: 600">
              参考目标：{{ goalsBundle.active_goal.target_weight_kg }} kg
            </view>
            <view class="qyd-chip">
              {{ goalsBundle.active_goal.status === 'paused' ? '已暂停' : '进行中' }}
            </view>
          </view>
          <view v-if="goalsBundle.active_goal.target_date" class="qyd-muted">
            参考日期：{{ goalsBundle.active_goal.target_date }}
          </view>
          <view v-if="goalsBundle.active_goal.note" class="qyd-muted">
            备注：{{ goalsBundle.active_goal.note }}
          </view>

          <view class="qyd-chip-group" style="margin-top: 10px">
            <button
              v-if="goalsBundle.active_goal.status === 'active'"
              class="qyd-btn qyd-btn--secondary"
              @click="runGoalAction('pause')"
            >
              暂停目标
            </button>
            <button
              v-else
              class="qyd-btn qyd-btn--secondary"
              @click="runGoalAction('resume')"
            >
              恢复目标
            </button>
            <button class="qyd-btn qyd-btn--ghost" @click="showGoalForm = !showGoalForm">
              调整目标
            </button>
            <button class="qyd-btn qyd-btn--danger" @click="runGoalAction('cancel')">
              取消目标
            </button>
          </view>
        </view>

        <view v-if="!goalsBundle.active_goal || showGoalForm" style="margin-top: 12px">
          <input
            v-model="goalWeightInput"
            class="qyd-input"
            type="digit"
            placeholder="输入目标体重（单位 kg，20.0 - 300.0，如 60.0）"
            style="margin-bottom: 8px"
          />
          <picker mode="date" :value="goalDateInput" @change="onGoalDatePick">
            <view class="qyd-input" style="margin-bottom: 8px">
              {{ goalDateInput ? `可选日期：${goalDateInput}` : '可选参考日期（可留空）' }}
            </view>
          </picker>
          <input
            v-model="goalNoteInput"
            class="qyd-input"
            maxlength="200"
            placeholder="给自己留一句温和备注（选填）"
            style="margin-bottom: 10px"
          />
          <button class="qyd-btn qyd-btn--full" @click="saveGoal">
            {{ goalsBundle.active_goal ? '保存调整并保留历史' : '设定参考目标' }}
          </button>
        </view>

        <view v-if="goalError" class="qyd-banner qyd-banner--warn" style="margin-top: 10px">
          {{ goalError }}
        </view>

        <view v-if="goalsBundle.history.length > 0" style="margin-top: 14px">
          <view class="qyd-muted" style="font-weight: 600; margin-bottom: 6px">目标修改历史</view>
          <view v-for="item in goalsBundle.history" :key="item.id" class="history-line">
            <text>{{ item.target_weight_kg }} kg（{{ statusLabel(item.status) }}）</text>
            <text class="qyd-muted">{{ item.effective_from.slice(0, 10) }}</text>
          </view>
        </view>
      </view>

      <view v-else class="qyd-card">
        <view class="qyd-title">当前为生活习惯记录模式</view>
        <view class="qyd-muted">
          未成年或尚未确认成年的账户不展示减重目标与减重激励，专注记录作息、饮水与日常节奏。如需确认成年模式，可在「我的」页面自主声明。
        </view>
      </view>

      <!-- Concurrent habits & mood factual summary (no causal claims) -->
      <view v-if="stats" class="qyd-card">
        <view class="qyd-title">同期习惯与心情回顾</view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          以下仅呈现所选时间段内的记录事实，不推断习惯与体重之间的因果关系。
        </view>

        <view v-if="Object.keys(stats.habit_counts).length === 0" class="qyd-muted">
          该时间段内暂无习惯勾选记录。
        </view>
        <view v-else class="qyd-chip-group">
          <view v-for="(count, name) in stats.habit_counts" :key="name" class="qyd-chip">
            {{ name }} · {{ count }} 次
          </view>
        </view>

        <view v-if="Object.keys(stats.mood_counts).length > 0" class="qyd-chip-group">
          <view v-for="(count, m) in stats.mood_counts" :key="m" class="qyd-chip">
            心情：{{ moodLabel(String(m)) }} · {{ count }} 次
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import AuthGateCard from '../../components/AuthGateCard.vue'
import ConflictBanner from '../../components/ConflictBanner.vue'
import WeightTrendChart, { type TrendPoint } from '../../components/WeightTrendChart.vue'
import { refreshCurrentUser, sessionState } from '../../stores/session'
import { ApiError, apiRequest } from '../../utils/api'
import { getHkToday, shiftIsoDate } from '../../utils/date'
import { validateWeightInput } from '../../utils/weight'

interface WeightGoal {
  id: string
  target_weight_kg: string
  target_date: string | null
  status: string
  effective_from: string
  effective_to: string | null
  note: string | null
  version: number
}

interface GoalsBundle {
  goals_enabled: boolean
  age_mode: string
  active_goal: WeightGoal | null
  history: WeightGoal[]
}

interface StatisticsData {
  from_date: string
  to_date: string
  weight_sample_count: number
  average_weight_kg: string | null
  period_change: {
    start_date: string
    start_weight_kg: string
    end_date: string
    end_weight_kg: string
    delta_kg: string
  } | null
  goals_enabled: boolean
  active_goal: WeightGoal | null
  habit_counts: Record<string, number>
  mood_counts: Record<string, number>
  points: TrendPoint[]
}

const todayHk = ref(getHkToday())
const rangeMode = ref<'7d' | '30d' | 'custom'>('30d')
const toDate = ref(todayHk.value)
const fromDate = ref(shiftIsoDate(todayHk.value, -29))

const stats = ref<StatisticsData | null>(null)
const goalsBundle = ref<GoalsBundle | null>(null)
const showGoalLine = ref(true)
const showGoalForm = ref(false)
const goalWeightInput = ref('')
const goalDateInput = ref('')
const goalNoteInput = ref('')
const goalError = ref('')
const goalConflict = ref('')

onShow(() => {
  todayHk.value = getHkToday()
  void initPage()
})

async function initPage() {
  const user = await refreshCurrentUser()
  if (user) {
    showGoalLine.value = !user.hide_goal_line_on_trend
    await loadAll()
  }
}

async function loadAll() {
  await Promise.all([loadStats(), loadGoals()])
}

function applyPresetRange(mode: '7d' | '30d') {
  rangeMode.value = mode
  toDate.value = todayHk.value
  fromDate.value = shiftIsoDate(todayHk.value, mode === '7d' ? -6 : -29)
  void loadStats()
}

function onFromChange(e: any) {
  fromDate.value = String(e?.detail?.value || fromDate.value)
}

function onToChange(e: any) {
  toDate.value = String(e?.detail?.value || toDate.value)
}

function onGoalDatePick(e: any) {
  goalDateInput.value = String(e?.detail?.value || '')
}

async function loadStats() {
  try {
    stats.value = await apiRequest<StatisticsData>(
      `/statistics?from=${fromDate.value}&to=${toDate.value}`,
    )
  } catch {
    // Keep last known stats on transient error
  }
}

async function loadGoals() {
  goalConflict.value = ''
  try {
    goalsBundle.value = await apiRequest<GoalsBundle>('/goals')
    if (goalsBundle.value.active_goal) {
      goalWeightInput.value = goalsBundle.value.active_goal.target_weight_kg
      goalDateInput.value = goalsBundle.value.active_goal.target_date || ''
      goalNoteInput.value = goalsBundle.value.active_goal.note || ''
    }
  } catch {
    // Ignore transient failure
  }
}

async function saveGoal() {
  goalError.value = ''
  goalConflict.value = ''
  const check = validateWeightInput(goalWeightInput.value)
  if (!check.valid || !check.normalized) {
    goalError.value = check.error || '请输入有效的目标体重（单位 kg）'
    return
  }

  try {
    const active = goalsBundle.value?.active_goal
    if (active) {
      await apiRequest(`/goals/${active.id}/adjust`, {
        method: 'POST',
        data: {
          expected_version: active.version,
          target_weight_kg: check.normalized,
          target_date: goalDateInput.value || null,
          clear_target_date: !goalDateInput.value,
          note: goalNoteInput.value.trim() || null,
        },
      })
    } else {
      await apiRequest('/goals', {
        method: 'POST',
        data: {
          target_weight_kg: check.normalized,
          target_date: goalDateInput.value || null,
          note: goalNoteInput.value.trim() || null,
        },
      })
    }
    showGoalForm.value = false
    await loadAll()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      goalConflict.value = err.message
    } else if (err instanceof Error) {
      goalError.value = err.message
    }
  }
}

async function runGoalAction(action: 'pause' | 'resume' | 'cancel') {
  const active = goalsBundle.value?.active_goal
  if (!active) return
  goalError.value = ''
  goalConflict.value = ''
  try {
    await apiRequest(`/goals/${active.id}/${action}`, {
      method: 'POST',
      data: { expected_version: active.version },
    })
    await loadAll()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      goalConflict.value = err.message
    } else if (err instanceof Error) {
      goalError.value = err.message
    }
  }
}

function statusLabel(s: string): string {
  const map: Record<string, string> = {
    active: '进行中',
    paused: '已暂停',
    cancelled: '已取消',
    superseded: '已调整',
  }
  return map[s] || s
}

function moodLabel(m: string): string {
  const map: Record<string, string> = {
    calm: '平静',
    happy: '开心',
    neutral: '平淡',
    tired: '疲惫',
    stressed: '有压力',
  }
  return map[m] || m
}
</script>

<style scoped lang="scss">
.metric-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: 12px;
}

.metric-box {
  background: #F4F9FF;
  border: 1px solid #E5EFFB;
  border-radius: 14px;
  padding: 10px 12px;
}

.metric-box--wide {
  grid-column: span 2;
}

.metric-value {
  font-size: 16px;
  font-weight: 700;
  color: #1E293B;
  margin-top: 4px;
}

.goal-active {
  background: #F4F9FF;
  border: 1px solid #E5EFFB;
  border-radius: 14px;
  padding: 12px;
}

.history-line {
  display: flex;
  justify-content: space-between;
  font-size: 13px;
  padding: 6px 0;
  border-bottom: 1px solid #EEF4FC;
}
</style>
