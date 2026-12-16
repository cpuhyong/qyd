<template>
  <view class="qyd-page" :class="{ 'qyd-page--large': largeFontMode }">
    <AuthGateCard v-if="!sessionState.user" @authenticated="loadDayAndHabits" />

    <view v-else>
      <!-- Top Date Bar + Large Font Toggle + Calendar Pill -->
      <view class="top-header">
        <view class="date-heading-group">
          <text class="date-heading">{{ selectedDateHeading }}</text>
          <text class="weekday-tag">周{{ selectedWeekday }}</text>
        </view>
        <view class="top-actions">
          <view
            class="qyd-pill-white"
            :class="{ 'qyd-pill-white--active': largeFontMode }"
            @click="largeFontMode = !largeFontMode"
          >
            简洁大字
          </view>
          <picker mode="date" :value="selectedDate" :end="todayHk" @change="onDatePick">
            <view class="qyd-pill-white">
              <image src="/static/icons/calendar.png" class="qyd-icon-sm" />
              <text>日历</text>
            </view>
          </picker>
        </view>
      </view>

      <!-- 7-Day Horizontal Calendar Strip (Zero-pressure: unlogged days simply show '—') -->
      <view class="week-strip">
        <view
          v-for="d in weekDates"
          :key="d"
          class="week-day"
          :class="{ 'week-day--active': selectedDate === d }"
          @click="selectDate(d)"
        >
          <text class="week-day-top">{{ d === todayHk ? '今天' : getWeekdayShort(d) }}</text>
          <text class="week-day-num">{{ Number(d.slice(8, 10)) }}</text>
          <text class="week-day-status">
            {{ entryDateSet.has(d) ? '已记' : selectedDate === d ? '待记' : '—' }}
          </text>
        </view>
      </view>

      <ConflictBanner :message="conflictMessage" @reload="loadSelectedEntry" />
      <view v-if="networkError" class="qyd-banner qyd-banner--warn">{{ networkError }}</view>
      <view v-if="statusNotice" class="qyd-banner">{{ statusNotice }}</view>

      <!-- Hero Today Card with Coastal Lighthouse Watercolor Illustration -->
      <view class="qyd-card qyd-scenic-card hero-card">
        <image src="/static/images/hero-coast.png" mode="aspectFill" class="hero-bg" />

        <view class="qyd-scenic-content">
          <view class="hero-top-label" @click="temporarilyRevealWeight = !temporarilyRevealWeight">
            <image src="/static/icons/pencil.png" class="qyd-icon-sm" />
            <text class="hero-tag-text">
              {{ selectedDate === todayHk ? '今日体重' : `${selectedDate.slice(5)} 补记体重` }}
            </text>
            <text v-if="sessionState.user.hide_weight_on_home" class="hero-privacy-pill">
              {{ shouldHideWeight ? '已隐藏 · 点此查看' : '隐藏数字' }}
            </text>
          </view>

          <!-- Large tappable weight input area -->
          <view class="hero-weight-row" @click="showDirectInput = true">
            <text v-if="!showDirectInput" class="hero-weight-display">
              {{
                weightInput
                  ? shouldHideWeight
                    ? '***'
                    : weightInput
                  : '点此输入'
              }}
            </text>
            <input
              v-else
              v-model="weightInput"
              class="hero-weight-inline-input"
              :password="shouldHideWeight"
              type="digit"
              focus
              placeholder="如 62.5"
              @blur="showDirectInput = false"
            />
            <text class="hero-unit">(kg)</text>
          </view>

          <view class="hero-helper-text">
            <text v-if="existingEntry?.weight_kg">
              当日已有记录（{{ shouldHideWeight ? '***' : existingEntry.weight_kg }} kg · v{{
                existingEntry.version
              }}），保存将更新原记录
            </text>
            <text v-else>体重选填，不称重也能保存日常习惯</text>
          </view>

          <!-- Visual Ruler + 0.1kg Stepper -->
          <view class="ruler-control">
            <view class="step-circle" @click="nudgeWeight(-0.1)">−</view>
            <view class="ruler-track">
              <view
                v-for="tick in RULER_TICKS"
                :key="tick"
                class="ruler-tick"
                :class="{
                  'ruler-tick--major': tick % 5 === 0,
                  'ruler-tick--center': tick === 10,
                }"
              />
              <view class="ruler-pointer" />
            </view>
            <view class="step-circle" @click="nudgeWeight(0.1)">+</view>
          </view>

          <!-- Primary Azure CTA Button -->
          <button class="qyd-btn qyd-btn--full hero-cta" :disabled="saving" @click="saveEntry">
            {{
              saving
                ? '保存中...'
                : existingEntry
                  ? '更新当日记录'
                  : weightInput
                    ? '记录今天的体重与习惯'
                    : '记录今天的生活习惯'
            }}
          </button>

          <!-- Split Footer Links inside Hero Card -->
          <view class="hero-footer">
            <view class="hero-footer-item" @click="showDetailsPanel = !showDetailsPanel">
              <image src="/static/icons/checklist.png" class="qyd-icon-sm" />
              <text>{{ showDetailsPanel ? '收起详细习惯' : '详细习惯与心情' }}</text>
            </view>
            <view class="hero-footer-divider" />
            <view class="hero-footer-item" @click="switchToTab('/pages/journal/index')">
              <image src="/static/icons/clock.png" class="qyd-icon-sm" />
              <text>写篇私人日记</text>
            </view>
          </view>
        </view>
      </view>

      <!-- Gentle Guidance Card ("从今天这一笔开始") -->
      <view class="qyd-card guidance-card">
        <view class="qyd-title" style="margin-bottom: 6px">从今天这一笔开始</view>
        <view class="qyd-subtitle" style="margin-bottom: 14px">
          不用先定目标，也没有断签惩罚。按自己的节奏记录，两天以上即可看到温和趋势变化。
        </view>
        <view class="qyd-row">
          <text class="qyd-link" @click="switchToTab('/pages/trend/index')">查看趋势统计 ›</text>
          <text
            v-if="sessionState.user.goals_enabled"
            class="qyd-link"
            @click="switchToTab('/pages/trend/index')"
          >
            管理体重目标 ›
          </text>
          <text v-else class="qyd-link" @click="switchToTab('/pages/me/index')">
            生活习惯模式 ›
          </text>
        </view>
      </view>

      <!-- 4-Column Colorful Quick Action Icons Card -->
      <view class="qyd-card action-grid-card">
        <view class="action-grid">
          <view class="action-tile" @click="switchToTab('/pages/me/index')">
            <image src="/static/icons/action-export.png" class="action-icon" />
            <text class="action-label">记录导出</text>
          </view>
          <view class="action-tile" @click="switchToTab('/pages/trend/index')">
            <image src="/static/icons/action-trend.png" class="action-icon" />
            <text class="action-label">趋势分析</text>
          </view>
          <view class="action-tile" @click="switchToTab('/pages/journal/index')">
            <image src="/static/icons/action-journal.png" class="action-icon" />
            <text class="action-label">私人历程</text>
          </view>
          <view class="action-tile" @click="switchToTab('/pages/share/index')">
            <image src="/static/icons/action-share.png" class="action-icon" />
            <text class="action-label">分享海报</text>
          </view>
        </view>
      </view>

      <!-- Detailed Habits, Mood & Note Card -->
      <view v-if="showDetailsPanel" class="qyd-card">
        <view class="qyd-row" style="margin-bottom: 6px">
          <view class="qyd-row-inline">
            <image src="/static/icons/checklist.png" class="qyd-icon-sm" />
            <view class="qyd-title" style="margin-bottom: 0">生活习惯与心情（选填）</view>
          </view>
          <text v-if="existingEntry" class="delete-link" @click="confirmDeleteEntry">删除当日记录</text>
        </view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          只记录愿意勾选的项，未勾选不记零、不扣分。
        </view>

        <view class="qyd-chip-group">
          <view
            v-for="habit in habits"
            :key="habit.id"
            class="qyd-chip"
            :class="{ 'qyd-chip--active': selectedHabitIds.includes(habit.id) }"
            @click="toggleHabit(habit.id)"
          >
            {{ selectedHabitIds.includes(habit.id) ? '✓ ' : '' }}{{ habit.name }}
          </view>
        </view>

        <view class="qyd-row" style="margin-top: 12px; margin-bottom: 14px">
          <input
            v-model="newHabitName"
            class="qyd-input"
            style="flex: 1"
            maxlength="40"
            placeholder="添加自定义习惯（如：散步、早睡）"
          />
          <button class="qyd-btn qyd-btn--secondary" @click="addCustomHabit">添加</button>
        </view>

        <view class="qyd-muted" style="margin-bottom: 6px">今日心情：</view>
        <view class="qyd-chip-group" style="margin-bottom: 12px">
          <view
            v-for="m in MOOD_OPTIONS"
            :key="m.value"
            class="qyd-chip"
            :class="{ 'qyd-chip--active': mood === m.value }"
            @click="mood = mood === m.value ? null : m.value"
          >
            {{ m.emoji }} {{ m.label }}
          </view>
        </view>

        <textarea
          v-model="noteInput"
          class="qyd-textarea"
          maxlength="500"
          placeholder="写一句今天的作息、饮食或小感受（最多 500 字）"
        />
      </view>

      <!-- Recent Records Card -->
      <view class="qyd-card">
        <view class="qyd-row" style="margin-bottom: 8px">
          <view class="qyd-title" style="margin-bottom: 0">近期记录回顾</view>
          <text class="qyd-muted">近 14 天共 {{ recentEntries.length }} 条</text>
        </view>
        <view v-if="recentEntries.length === 0" class="qyd-muted">
          暂无记录，点上方按钮开始第一笔轻松记录吧。
        </view>
        <view
          v-for="item in recentEntries"
          :key="item.id"
          class="history-row"
          @click="selectDate(item.entry_date)"
        >
          <view>
            <text style="font-weight: 600; color: #1E293B">{{ item.entry_date }}</text>
            <text class="qyd-muted" style="margin-left: 8px">
              {{ item.habits.length > 0 ? `习惯 ${item.habits.length} 项` : '简记' }}
            </text>
          </view>
          <view class="history-weight">
            {{
              item.weight_kg
                ? shouldHideWeight
                  ? '*** kg'
                  : `${item.weight_kg} kg`
                : '未称重'
            }}
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import AuthGateCard from '../../components/AuthGateCard.vue'
import ConflictBanner from '../../components/ConflictBanner.vue'
import { refreshCurrentUser, sessionState } from '../../stores/session'
import { ApiError, apiRequest } from '../../utils/api'
import {
  formatMonthDayHeading,
  getHkToday,
  getWeekdayShort,
  isFutureHkDate,
  listWeekStripDates,
  shiftIsoDate,
} from '../../utils/date'
import { MAX_WEIGHT_KG, MIN_WEIGHT_KG, validateWeightInput } from '../../utils/weight'

interface HabitDef {
  id: string
  name: string
  is_preset: boolean
  is_active: boolean
  version: number
}

interface DailyEntry {
  id: string
  entry_date: string
  weight_kg: string | null
  mood: string | null
  note: string | null
  habits: { habit_definition_id: string | null; habit_name_snapshot: string; completed: boolean }[]
  version: number
}

const MOOD_OPTIONS = [
  { value: 'calm', label: '平静', emoji: '🌤️' },
  { value: 'happy', label: '开心', emoji: '😊' },
  { value: 'neutral', label: '平淡', emoji: '☁️' },
  { value: 'tired', label: '疲惫', emoji: '🌙' },
  { value: 'stressed', label: '有压力', emoji: '🍃' },
]

const RULER_TICKS = Array.from({ length: 21 }, (_, idx) => idx)

const todayHk = ref(getHkToday())
const selectedDate = ref(todayHk.value)
const largeFontMode = ref(false)
const showDirectInput = ref(false)
const showDetailsPanel = ref(true)

const weekDates = computed(() => listWeekStripDates(todayHk.value))
const selectedDateHeading = computed(() => formatMonthDayHeading(selectedDate.value))
const selectedWeekday = computed(() => getWeekdayShort(selectedDate.value))

const habits = ref<HabitDef[]>([])
const recentEntries = ref<DailyEntry[]>([])
const existingEntry = ref<DailyEntry | null>(null)
const entryDateSet = computed(() => new Set(recentEntries.value.map((e) => e.entry_date)))

const weightInput = ref('')
const selectedHabitIds = ref<string[]>([])
const mood = ref<string | null>(null)
const noteInput = ref('')
const newHabitName = ref('')
const temporarilyRevealWeight = ref(false)

const saving = ref(false)
const statusNotice = ref('')
const networkError = ref('')
const conflictMessage = ref('')

const shouldHideWeight = computed(
  () => Boolean(sessionState.user?.hide_weight_on_home) && !temporarilyRevealWeight.value,
)

onShow(() => {
  todayHk.value = getHkToday()
  void initPage()
})

async function initPage() {
  if (!sessionState.user) {
    await refreshCurrentUser()
  }
  if (sessionState.user) {
    await loadDayAndHabits()
  }
}

async function loadDayAndHabits() {
  await Promise.all([loadHabits(), loadSelectedEntry(), loadRecentEntries()])
}

async function loadHabits() {
  try {
    habits.value = await apiRequest<HabitDef[]>('/habits')
  } catch {
    // Keep existing list on transient failure
  }
}

async function loadRecentEntries() {
  try {
    const from = shiftIsoDate(todayHk.value, -13)
    recentEntries.value = await apiRequest<DailyEntry[]>(
      `/entries?from=${from}&to=${todayHk.value}`,
    )
  } catch {
    // Ignore transient failure
  }
}

async function loadSelectedEntry() {
  conflictMessage.value = ''
  networkError.value = ''
  try {
    const entry = await apiRequest<DailyEntry>(`/entries/${selectedDate.value}`)
    existingEntry.value = entry
    weightInput.value = entry.weight_kg || ''
    mood.value = entry.mood
    noteInput.value = entry.note || ''
    selectedHabitIds.value = entry.habits
      .map((h) => h.habit_definition_id)
      .filter((id): id is string => Boolean(id))
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      existingEntry.value = null
      weightInput.value = ''
      mood.value = null
      noteInput.value = ''
      selectedHabitIds.value = []
      return
    }
    if (err instanceof ApiError && err.isNetworkError) {
      networkError.value = err.message
    }
  }
}

function nudgeWeight(delta: number) {
  const currentNum = Number(weightInput.value)
  const base = Number.isFinite(currentNum) && weightInput.value.trim() ? currentNum : 60.0
  const next = Math.min(MAX_WEIGHT_KG, Math.max(MIN_WEIGHT_KG, Math.round((base + delta) * 10) / 10))
  weightInput.value = next.toFixed(1)
}

function selectDate(d: string) {
  if (isFutureHkDate(d)) {
    statusNotice.value = '不能将未来日期作为已发生的记录保存'
    return
  }
  selectedDate.value = d
  statusNotice.value = ''
  void loadSelectedEntry()
}

function onDatePick(event: any) {
  const picked = String(event?.detail?.value || '')
  if (picked) {
    selectDate(picked)
  }
}

function toggleHabit(id: string) {
  const idx = selectedHabitIds.value.indexOf(id)
  if (idx >= 0) {
    selectedHabitIds.value.splice(idx, 1)
  } else {
    selectedHabitIds.value.push(id)
  }
}

function switchToTab(url: string) {
  uni.switchTab({ url })
}

async function addCustomHabit() {
  const name = newHabitName.value.trim()
  if (!name) return
  try {
    const created = await apiRequest<HabitDef>('/habits', {
      method: 'POST',
      data: { name },
    })
    habits.value.push(created)
    selectedHabitIds.value.push(created.id)
    newHabitName.value = ''
    statusNotice.value = `已添加习惯“${created.name}”`
  } catch (err: any) {
    networkError.value = err?.message || '添加习惯失败'
  }
}

async function saveEntry() {
  statusNotice.value = ''
  networkError.value = ''
  conflictMessage.value = ''

  if (isFutureHkDate(selectedDate.value)) {
    networkError.value = '不能将未来日期保存为已发生记录'
    return
  }

  const weightCheck = validateWeightInput(weightInput.value)
  if (!weightCheck.valid) {
    networkError.value = weightCheck.error || '体重格式无效'
    return
  }

  saving.value = true
  try {
    const saved = await apiRequest<DailyEntry>(`/entries/${selectedDate.value}`, {
      method: 'PUT',
      data: {
        weight_kg: weightCheck.normalized,
        mood: mood.value,
        note: noteInput.value.trim() || null,
        habits: selectedHabitIds.value.map((id) => ({
          habit_definition_id: id,
          completed: true,
        })),
        expected_version: existingEntry.value ? existingEntry.value.version : 0,
      },
    })
    existingEntry.value = saved
    weightInput.value = saved.weight_kg || ''
    statusNotice.value = `已保存 ${saved.entry_date} 的记录（版本 v${saved.version}）`
    await loadRecentEntries()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      conflictMessage.value = err.message
    } else if (err instanceof ApiError && err.isNetworkError) {
      networkError.value = '网络异常，本次修改尚未保存（您的输入已保留，恢复网络后请重新点击保存）'
    } else if (err instanceof Error) {
      networkError.value = err.message
    }
  } finally {
    saving.value = false
  }
}

function confirmDeleteEntry() {
  if (!existingEntry.value) return
  uni.showModal({
    title: '删除当日记录',
    content: `确定要删除 ${selectedDate.value} 的记录吗？此操作无法撤销。`,
    success: (res) => {
      if (res.confirm) {
        void deleteEntry()
      }
    },
  })
}

async function deleteEntry() {
  if (!existingEntry.value) return
  saving.value = true
  networkError.value = ''
  conflictMessage.value = ''
  try {
    await apiRequest(
      `/entries/${selectedDate.value}?expected_version=${existingEntry.value.version}`,
      { method: 'DELETE' },
    )
    existingEntry.value = null
    weightInput.value = ''
    mood.value = null
    noteInput.value = ''
    selectedHabitIds.value = []
    statusNotice.value = `已删除 ${selectedDate.value} 的记录`
    await loadRecentEntries()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      conflictMessage.value = err.message
    } else if (err instanceof Error) {
      networkError.value = err.message
    }
  } finally {
    saving.value = false
  }
}
</script>

<style scoped lang="scss">
.top-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
  gap: 8px;
}

.date-heading-group {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.date-heading {
  font-size: 24px;
  font-weight: 700;
  color: #16243E;
  letter-spacing: 0.4px;
}

.weekday-tag {
  font-size: 14px;
  color: #556680;
  font-weight: 500;
}

.top-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.week-strip {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 4px;
  margin-bottom: 14px;
}

.week-day {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 9px 2px;
  border-radius: 16px;
  color: #334155;
  transition: all 0.16s ease;
}

.week-day--active {
  background: linear-gradient(180deg, #2C7BF7 0%, #1B64EC 100%);
  color: #FFFFFF;
  box-shadow: 0 8px 18px rgba(30, 107, 241, 0.28);
}

.week-day-top {
  font-size: 12px;
  opacity: 0.85;
}

.week-day-num {
  font-size: 17px;
  font-weight: 700;
  margin: 3px 0 2px;
}

.week-day-status {
  font-size: 11px;
  opacity: 0.82;
}

.hero-card {
  padding: 20px 18px 14px;
}

.hero-bg {
  position: absolute;
  top: 0;
  right: 0;
  width: 100%;
  height: 175px;
  z-index: 0;
  pointer-events: none;
}

.hero-top-label {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
}

.hero-tag-text {
  font-size: 14px;
  font-weight: 600;
  color: #1E6BF1;
}

.hero-privacy-pill {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: #EBF3FF;
  color: #1E6BF1;
}

.hero-weight-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
  min-height: 46px;
  margin-bottom: 4px;
}

.hero-weight-display {
  font-size: 34px;
  font-weight: 700;
  color: #2A3B52;
  letter-spacing: -0.5px;
}

.hero-weight-inline-input {
  width: 150px;
  font-size: 32px;
  font-weight: 700;
  color: #1E6BF1;
  border-bottom: 2px solid #1E6BF1;
  padding: 2px 0;
}

.hero-unit {
  font-size: 15px;
  font-weight: 600;
  color: #475569;
}

.hero-helper-text {
  font-size: 13px;
  color: #64748B;
  margin-bottom: 16px;
}

.ruler-control {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.step-circle {
  width: 40px;
  height: 40px;
  border-radius: 999px;
  background: #EDF4FF;
  color: #1E6BF1;
  font-size: 24px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.ruler-track {
  position: relative;
  flex: 1;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px;
}

.ruler-tick {
  width: 2px;
  height: 12px;
  border-radius: 2px;
  background: #DCE5F2;
}

.ruler-tick--major {
  height: 22px;
  background: #B8C8DF;
}

.ruler-tick--center {
  height: 28px;
  width: 3px;
  background: #1E6BF1;
}

.ruler-pointer {
  position: absolute;
  top: 0;
  left: 50%;
  transform: translateX(-50%);
  width: 7px;
  height: 7px;
  border-radius: 999px;
  background: #3B82F6;
}

.hero-cta {
  height: 48px;
  font-size: 16px;
  border-radius: 16px;
}

.hero-footer {
  display: flex;
  align-items: center;
  justify-content: space-around;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid #EEF4FC;
}

.hero-footer-item {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: #475569;
  font-weight: 500;
}

.hero-footer-divider {
  width: 1px;
  height: 16px;
  background: #E2ECF8;
}

.action-grid-card {
  padding: 16px 12px;
}

.action-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 8px;
}

.action-tile {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}

.action-icon {
  width: 44px;
  height: 44px;
}

.action-label {
  font-size: 13px;
  color: #334155;
  font-weight: 500;
}

.delete-link {
  font-size: 13px;
  color: #C24D33;
}

.history-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 11px 0;
  border-bottom: 1px solid #EEF4FC;
}

.history-row:last-child {
  border-bottom: none;
}

.history-weight {
  font-size: 14px;
  font-weight: 600;
  color: #1E6BF1;
}
</style>
