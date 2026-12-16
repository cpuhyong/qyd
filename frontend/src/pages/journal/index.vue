<template>
  <view class="qyd-page">
    <AuthGateCard v-if="!sessionState.user" @authenticated="loadJournals" />

    <view v-else>
      <view class="qyd-card">
        <view class="qyd-row-inline" style="margin-bottom: 6px">
          <image src="/static/icons/action-journal.png" class="qyd-icon-md" />
          <view class="qyd-title" style="margin-bottom: 0">
            {{ editingId ? '编辑私人日记' : '写一篇私人日记' }}
          </view>
        </view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          仅本人可见，支持同一天多篇记录；首版仅保存纯文字，不上传照片，不生成公开链接。
        </view>

        <ConflictBanner :message="conflictMessage" @reload="loadJournals" />

        <view v-if="errorMsg" class="qyd-banner qyd-banner--warn">{{ errorMsg }}</view>
        <view v-if="noticeMsg" class="qyd-banner">{{ noticeMsg }}</view>

        <picker
          v-if="!editingId"
          mode="date"
          :value="draftDate"
          :end="todayHk"
          @change="onDateChange"
        >
          <view class="qyd-input" style="margin-bottom: 8px">日期：{{ draftDate }}</view>
        </picker>

        <input
          v-model="draftTitle"
          class="qyd-input"
          maxlength="120"
          placeholder="可选标题（可留空）"
          style="margin-bottom: 8px"
        />

        <textarea
          v-model="draftContent"
          class="qyd-textarea"
          maxlength="10000"
          placeholder="记录今天的心情、体会或想对自己说的话..."
          style="min-height: 120px; margin-bottom: 10px"
        />

        <view class="qyd-row">
          <button class="qyd-btn" style="flex: 1" :disabled="saving" @click="submitJournal">
            {{ saving ? '保存中...' : editingId ? '保存修改' : '保存日记' }}
          </button>
          <button v-if="editingId" class="qyd-btn qyd-btn--ghost" @click="resetDraft">
            取消编辑
          </button>
        </view>
      </view>

      <view class="qyd-card">
        <view class="qyd-title">我的历程（共 {{ journals.length }} 篇）</view>
        <view v-if="journals.length === 0" class="qyd-muted">
          还没有私人日记。想记录时再写就好。
        </view>

        <view v-for="item in journals" :key="item.id" class="journal-item">
          <view class="qyd-row">
            <view style="font-weight: 600">{{ item.title || '无标题' }}</view>
            <view class="qyd-muted">{{ item.entry_date }}</view>
          </view>
          <!-- Strictly plain text interpolation, never v-html -->
          <view class="journal-body qyd-prewrap">{{ item.content }}</view>
          <view class="qyd-row" style="margin-top: 8px">
            <text class="qyd-muted">版本 v{{ item.version }}</text>
            <view class="qyd-row" style="gap: 8px">
              <button class="qyd-btn qyd-btn--secondary" @click="startEdit(item)">编辑</button>
              <button class="qyd-btn qyd-btn--danger" @click="confirmDelete(item)">删除</button>
            </view>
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
import { refreshCurrentUser, sessionState } from '../../stores/session'
import { ApiError, apiRequest, generateIdempotencyKey } from '../../utils/api'
import { getHkToday, isFutureHkDate } from '../../utils/date'

interface JournalItem {
  id: string
  entry_date: string
  title: string | null
  content: string
  version: number
  created_at: string
  updated_at: string
}

const todayHk = ref(getHkToday())
const journals = ref<JournalItem[]>([])
const draftDate = ref(todayHk.value)
const draftTitle = ref('')
const draftContent = ref('')
const draftIdempotencyKey = ref(generateIdempotencyKey('journal'))

const editingId = ref<string | null>(null)
const editingVersion = ref<number>(1)

const saving = ref(false)
const errorMsg = ref('')
const noticeMsg = ref('')
const conflictMessage = ref('')

onShow(() => {
  todayHk.value = getHkToday()
  void initPage()
})

async function initPage() {
  if (!sessionState.user) {
    await refreshCurrentUser()
  }
  if (sessionState.user) {
    await loadJournals()
  }
}

async function loadJournals() {
  conflictMessage.value = ''
  try {
    journals.value = await apiRequest<JournalItem[]>('/journals?limit=100')
  } catch (err: any) {
    if (err instanceof ApiError && err.isNetworkError) {
      errorMsg.value = err.message
    }
  }
}

function onDateChange(e: any) {
  const d = String(e?.detail?.value || '')
  if (d && !isFutureHkDate(d)) {
    draftDate.value = d
  }
}

function resetDraft() {
  editingId.value = null
  editingVersion.value = 1
  draftDate.value = todayHk.value
  draftTitle.value = ''
  draftContent.value = ''
  draftIdempotencyKey.value = generateIdempotencyKey('journal')
  conflictMessage.value = ''
}

function startEdit(item: JournalItem) {
  editingId.value = item.id
  editingVersion.value = item.version
  draftDate.value = item.entry_date
  draftTitle.value = item.title || ''
  draftContent.value = item.content
  errorMsg.value = ''
  noticeMsg.value = ''
  conflictMessage.value = ''
}

async function submitJournal() {
  errorMsg.value = ''
  noticeMsg.value = ''
  conflictMessage.value = ''

  if (!draftContent.value.trim()) {
    errorMsg.value = '请先输入日记正文'
    return
  }

  saving.value = true
  try {
    if (editingId.value) {
      await apiRequest<JournalItem>(`/journals/${editingId.value}`, {
        method: 'PUT',
        data: {
          title: draftTitle.value.trim() || null,
          content: draftContent.value.trim(),
          expected_version: editingVersion.value,
        },
      })
      noticeMsg.value = '日记已更新'
    } else {
      await apiRequest<JournalItem>('/journals', {
        method: 'POST',
        headers: {
          'Idempotency-Key': draftIdempotencyKey.value,
        },
        data: {
          entry_date: draftDate.value,
          title: draftTitle.value.trim() || null,
          content: draftContent.value.trim(),
          idempotency_key: draftIdempotencyKey.value,
        },
      })
      noticeMsg.value = '日记已保存'
    }
    resetDraft()
    await loadJournals()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      conflictMessage.value = err.message
    } else if (err instanceof ApiError && err.isNetworkError) {
      // Keep draft AND same idempotency key so retrying will never create duplicates!
      errorMsg.value = '网络异常，日记尚未保存（输入已保留，恢复网络后请直接重试）'
    } else if (err instanceof Error) {
      errorMsg.value = err.message
    }
  } finally {
    saving.value = false
  }
}

function confirmDelete(item: JournalItem) {
  uni.showModal({
    title: '删除日记',
    content: '确定删除这篇私人日记吗？删除后不可恢复。',
    success: (res) => {
      if (res.confirm) {
        void deleteJournal(item)
      }
    },
  })
}

async function deleteJournal(item: JournalItem) {
  errorMsg.value = ''
  conflictMessage.value = ''
  try {
    await apiRequest(`/journals/${item.id}?expected_version=${item.version}`, {
      method: 'DELETE',
    })
    if (editingId.value === item.id) {
      resetDraft()
    }
    noticeMsg.value = '已删除日记'
    await loadJournals()
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      conflictMessage.value = err.message
    } else if (err instanceof Error) {
      errorMsg.value = err.message
    }
  }
}
</script>

<style scoped lang="scss">
.journal-item {
  padding: 12px 0;
  border-bottom: 1px solid #EEF4FC;
}

.journal-item:last-child {
  border-bottom: none;
}

.journal-body {
  margin-top: 8px;
  font-size: 15px;
  color: #1E293B;
}
</style>
