<template>
  <view class="qyd-page">
    <AuthGateCard v-if="!sessionState.user" @authenticated="loadAll" />

    <view v-else>
      <view v-if="noticeMsg" class="qyd-banner">{{ noticeMsg }}</view>
      <view v-if="errorMsg" class="qyd-banner qyd-banner--warn">{{ errorMsg }}</view>

      <!-- Avatar & Display Name (WeChat avatar/nickname are chosen by the user, never fetched silently) -->
      <view class="qyd-card">
        <view class="profile-head">
          <!-- #ifdef MP-WEIXIN -->
          <button class="avatar-btn" open-type="chooseAvatar" @chooseavatar="onChooseWechatAvatar">
            <image v-if="avatarUrl" :src="avatarUrl" class="avatar-img" mode="aspectFill" />
            <view v-else class="avatar-blank"><view class="avatar-blank-head" /><view class="avatar-blank-body" /></view>
          </button>
          <!-- #endif -->
          <!-- #ifndef MP-WEIXIN -->
          <view class="avatar-btn" @click="onPickAvatarFromAlbum">
            <image v-if="avatarUrl" :src="avatarUrl" class="avatar-img" mode="aspectFill" />
            <view v-else class="avatar-blank"><view class="avatar-blank-head" /><view class="avatar-blank-body" /></view>
          </view>
          <!-- #endif -->
          <view class="profile-meta">
            <view class="profile-name">{{ displayName }}</view>
            <view class="qyd-muted">
              {{ sessionState.user.has_avatar ? '点击头像可更换' : '点击头像设置（可选用微信头像）' }}
            </view>
            <text v-if="sessionState.user.has_avatar" class="remove-avatar-link" @click="removeAvatar">移除头像</text>
          </view>
        </view>

        <view class="qyd-row" style="margin-top: 12px">
          <input v-model="nicknameInput" class="qyd-input" style="flex: 1" maxlength="40" :type="nicknameInputType"
            placeholder="可选昵称（仅用于个人展示或主动分享）" />
          <button class="qyd-btn qyd-btn--secondary" @click="saveProfile({ nickname: nicknameInput })">
            保存
          </button>
        </view>
      </view>

      <!-- Profile & Age Mode -->
      <view class="qyd-card">
        <view class="qyd-row-inline" style="margin-bottom: 6px">
          <image src="/static/icons/shield.png" class="qyd-icon-md" />
          <view class="qyd-title" style="margin-bottom: 0">个人偏好与年龄段声明</view>
        </view>
        <view class="qyd-muted" style="margin-bottom: 8px">
          不默认收集完整生日、手机号或真实姓名。未确认成年或未成年仅进入生活习惯记录模式，成年可选目标。
        </view>

        <view class="qyd-muted" style="margin-bottom: 6px">年龄段自我声明：</view>
        <view class="qyd-chip-group" style="margin-bottom: 12px">
          <view class="qyd-chip" :class="{ 'qyd-chip--active': sessionState.user.age_mode === 'unconfirmed' }"
            @click="saveProfile({ age_mode: 'unconfirmed' })">
            暂未确认
          </view>
          <view class="qyd-chip" :class="{ 'qyd-chip--active': sessionState.user.age_mode === 'minor' }"
            @click="saveProfile({ age_mode: 'minor' })">
            未满 18 岁
          </view>
          <view class="qyd-chip" :class="{ 'qyd-chip--active': sessionState.user.age_mode === 'adult' }"
            @click="saveProfile({ age_mode: 'adult' })">
            已满 18 岁
          </view>
        </view>

        <view class="toggle-row" @click="saveProfile({ hide_weight_on_home: !sessionState.user.hide_weight_on_home })">
          <text>首页隐藏体重数字</text>
          <text class="qyd-muted">{{ sessionState.user.hide_weight_on_home ? '已开启' : '已关闭' }}</text>
        </view>
        <view class="toggle-row"
          @click="saveProfile({ hide_goal_line_on_trend: !sessionState.user.hide_goal_line_on_trend })">
          <text>趋势图默认隐藏目标线</text>
          <text class="qyd-muted">{{ sessionState.user.hide_goal_line_on_trend ? '已开启' : '已关闭' }}</text>
        </view>
        <view class="toggle-row" @click="saveProfile({ reminder_enabled: !sessionState.user.reminder_enabled })">
          <view>
            <view>自愿提醒偏好</view>
            <view class="qyd-muted">小程序提醒需核实订阅模板资格并真机验证后才启用</view>
          </view>
          <text class="qyd-muted">{{ sessionState.user.reminder_enabled ? '已开启' : '已关闭' }}</text>
        </view>
      </view>

      <!-- Mini Program Pairing Confirmation -->
      <view v-if="platform === 'mp-weixin'" class="qyd-card">
        <view class="qyd-title">配对手机网页版（H5）</view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          在手机浏览器打开「轻一点」网页版获取 6 位配对码，在此核对设备信息并确认连接同一账户。
        </view>
        <view class="qyd-row">
          <input v-model="pairCodeInput" class="qyd-input" style="flex: 1" maxlength="12" placeholder="输入 6 位配对码" />
          <button class="qyd-btn qyd-btn--secondary" @click="inspectPairCode">查看设备</button>
        </view>
        <view v-if="inspectedPairing" class="qyd-banner" style="margin-top: 10px">
          <view>待配对设备：{{ inspectedPairing.device_label }}</view>
          <button class="qyd-btn" style="margin-top: 8px" @click="confirmPairCode">
            确认授权该浏览器登录
          </button>
        </view>
      </view>

      <!-- Active Devices & Session Revocation -->
      <view class="qyd-card">
        <view class="qyd-title">已登录设备与会话（{{ sessions.length }}）</view>
        <view class="qyd-muted" style="margin-bottom: 8px">
          可随时撤销任一手机网页版或其他设备会话，撤销后立即失效。
        </view>
        <view v-for="s in sessions" :key="s.id" class="session-row">
          <view>
            <view style="font-weight: 500">
              {{ s.device_label }} {{ s.is_current ? '（当前设备）' : '' }}
            </view>
            <view class="qyd-muted">
              类型：{{ s.client_type === 'mp_weixin' ? '微信小程序' : '手机网页版' }} · 最近活跃
              {{ s.last_seen_at.slice(0, 16).replace('T', ' ') }} UTC
            </view>
          </view>
          <button class="qyd-btn qyd-btn--danger" @click="revokeDevice(s.id, s.is_current)">
            撤销
          </button>
        </view>
      </view>

      <!-- Data Export & Privacy -->
      <view class="qyd-card">
        <view class="qyd-row-inline" style="margin-bottom: 6px">
          <image src="/static/icons/action-export.png" class="qyd-icon-md" />
          <view class="qyd-title" style="margin-bottom: 0">数据导出与隐私说明</view>
        </view>
        <view class="qyd-muted" style="margin-bottom: 10px">
          当前隐私说明版本：{{ sessionState.user.privacy_policy_version }}
          <text v-if="sessionState.user.privacy_consented_at">
            （已确认于 {{ sessionState.user.privacy_consented_at.slice(0, 10) }}）
          </text>
        </view>
        <view class="qyd-row" style="gap: 10px; margin-bottom: 12px">
          <button class="qyd-btn qyd-btn--secondary" style="flex: 1" @click="exportData('json')">
            导出 JSON
          </button>
          <button class="qyd-btn qyd-btn--secondary" style="flex: 1" @click="exportData('csv')">
            导出 CSV
          </button>
        </view>

        <view class="qyd-banner">
          备份与删除说明：加密备份初始保留目标为 14 日。删除账户将立即撤销全部会话并清除在线数据，同时独立保留最小化删除抑制标识至相关备份过期，确保旧备份恢复后不会重新开放已删除账户。
        </view>

        <button class="qyd-btn qyd-btn--ghost qyd-btn--full" @click="handleLogout">
          退出当前登录
        </button>
      </view>

      <!-- Account Deletion -->
      <view class="qyd-card">
        <view class="qyd-title" style="color: #A64F37">删除账户</view>
        <view class="qyd-muted" style="margin-bottom: 8px">
          将立即撤销全部设备会话并删除您的记录、目标、日记与身份绑定。如需继续，请在下方输入“确认删除账户”：
        </view>
        <input v-model="deletePhrase" class="qyd-input" placeholder="请输入：确认删除账户" style="margin-bottom: 10px" />
        <button class="qyd-btn qyd-btn--danger qyd-btn--full" @click="handleDeleteAccount">
          永久删除账户
        </button>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import AuthGateCard from '../../components/AuthGateCard.vue'
import { logoutCurrentSession, refreshCurrentUser, sessionState } from '../../stores/session'
import { apiRequest } from '../../utils/api'
import {
  chooseAvatarFromAlbum,
  fetchAvatarDataUrl,
  uploadAvatarFromPath,
} from '../../utils/avatar'
import { getApiBaseUrl, getRuntimePlatform } from '../../utils/platform'

interface SessionItem {
  id: string
  client_type: string
  device_label: string
  is_current: boolean
  last_seen_at: string
}

const platform = getRuntimePlatform()
const nicknameInput = ref('')
const avatarUrl = ref('')
const nicknameInputType = platform === 'mp-weixin' ? 'nickname' : 'text'
const displayName = computed(() => sessionState.user?.nickname?.trim() || '默认用户')
const sessions = ref<SessionItem[]>([])
const pairCodeInput = ref('')
const inspectedPairing = ref<{ pairing_id: string; device_label: string } | null>(null)
const deletePhrase = ref('')
const noticeMsg = ref('')
const errorMsg = ref('')

onShow(() => {
  void loadAll()
})

async function loadAll() {
  noticeMsg.value = ''
  errorMsg.value = ''
  const user = await refreshCurrentUser()
  if (!user) return
  nicknameInput.value = user.nickname || ''
  await loadAvatar()
  await loadSessions()
}

async function loadAvatar() {
  if (!sessionState.user?.has_avatar) {
    avatarUrl.value = ''
    return
  }
  try {
    avatarUrl.value = await fetchAvatarDataUrl()
  } catch {
    avatarUrl.value = ''
  }
}

async function applyAvatarFromPath(path: string) {
  noticeMsg.value = ''
  errorMsg.value = ''
  try {
    await uploadAvatarFromPath(path)
    const user = await refreshCurrentUser()
    if (user) {
      await loadAvatar()
    }
    noticeMsg.value = '头像已更新'
  } catch (err: any) {
    errorMsg.value = err?.message || '头像保存失败'
  }
}

async function onChooseWechatAvatar(e: any) {
  const path = e?.detail?.avatarUrl
  if (path) {
    await applyAvatarFromPath(path)
  }
}

async function onPickAvatarFromAlbum() {
  try {
    const path = await chooseAvatarFromAlbum()
    await applyAvatarFromPath(path)
  } catch {
    // User cancelled the picker
  }
}

async function removeAvatar() {
  noticeMsg.value = ''
  errorMsg.value = ''
  try {
    const updated = await apiRequest('/me/avatar', { method: 'DELETE' })
    sessionState.user = updated
    avatarUrl.value = ''
    noticeMsg.value = '头像已移除'
  } catch (err: any) {
    errorMsg.value = err?.message || '移除头像失败'
  }
}

async function loadSessions() {
  try {
    sessions.value = await apiRequest<SessionItem[]>('/sessions')
  } catch {
    // Ignore transient failure
  }
}

async function saveProfile(patch: Record<string, any>) {
  noticeMsg.value = ''
  errorMsg.value = ''
  try {
    const updated = await apiRequest('/me', {
      method: 'PATCH',
      data: patch,
    })
    sessionState.user = updated
    nicknameInput.value = updated.nickname || ''
    noticeMsg.value = '偏好设置已保存'
  } catch (err: any) {
    errorMsg.value = err?.message || '保存失败'
  }
}

async function inspectPairCode() {
  errorMsg.value = ''
  noticeMsg.value = ''
  inspectedPairing.value = null
  if (!pairCodeInput.value.trim()) {
    errorMsg.value = '请输入 6 位配对码'
    return
  }
  try {
    inspectedPairing.value = await apiRequest('/auth/pairings/inspect', {
      method: 'POST',
      data: { pairing_code: pairCodeInput.value.trim() },
    })
  } catch (err: any) {
    errorMsg.value = err?.message || '配对码无效或已过期'
  }
}

async function confirmPairCode() {
  errorMsg.value = ''
  noticeMsg.value = ''
  try {
    await apiRequest('/auth/pairings/confirm', {
      method: 'POST',
      data: { pairing_code: pairCodeInput.value.trim() },
    })
    noticeMsg.value = '已授权该浏览器登录，网页端将在数秒内自动完成连接'
    pairCodeInput.value = ''
    inspectedPairing.value = null
    await loadSessions()
  } catch (err: any) {
    errorMsg.value = err?.message || '确认配对失败'
  }
}

async function revokeDevice(sessionId: string, isCurrent: boolean) {
  errorMsg.value = ''
  noticeMsg.value = ''
  try {
    await apiRequest(`/sessions/${sessionId}`, { method: 'DELETE' })
    if (isCurrent) {
      await logoutCurrentSession()
      return
    }
    noticeMsg.value = '已撤销该设备会话'
    await loadSessions()
  } catch (err: any) {
    errorMsg.value = err?.message || '撤销会话失败'
  }
}

async function exportData(format: 'json' | 'csv') {
  errorMsg.value = ''
  noticeMsg.value = ''
  if (platform === 'h5' && typeof window !== 'undefined') {
    window.open(`${getApiBaseUrl('h5')}/export?format=${format}`, '_blank')
    noticeMsg.value = `已发起 ${format.toUpperCase()} 导出下载`
    return
  }
  try {
    const content = await apiRequest<string>(`/export?format=${format}`, {
      responseType: 'text',
    })
    uni.setClipboardData({
      data: typeof content === 'string' ? content : JSON.stringify(content, null, 2),
      success: () => {
        noticeMsg.value = `已复制 ${format.toUpperCase()} 导出内容到剪贴板`
      },
    })
  } catch (err: any) {
    errorMsg.value = err?.message || '导出失败，请稍后重试'
  }
}

async function handleLogout() {
  await logoutCurrentSession()
  noticeMsg.value = '已退出当前设备登录'
}

async function handleDeleteAccount() {
  errorMsg.value = ''
  noticeMsg.value = ''
  if (deletePhrase.value.trim() !== '确认删除账户') {
    errorMsg.value = '请完整输入“确认删除账户”以确认操作'
    return
  }
  try {
    await apiRequest('/account', {
      method: 'DELETE',
      data: { confirm_phrase: deletePhrase.value.trim() },
    })
    deletePhrase.value = ''
    sessionState.user = null
    noticeMsg.value = '账户及在线数据已删除，全部会话已立即失效'
  } catch (err: any) {
    errorMsg.value = err?.message || '删除账户失败'
  }
}
</script>

<style scoped lang="scss">
.profile-head {
  display: flex;
  align-items: center;
  gap: 14px;
}

.avatar-btn {
  flex: none;
  width: 64px;
  height: 64px;
  padding: 0;
  margin: 0;
  border: none;
  border-radius: 50%;
  background: transparent;
  overflow: hidden;
  line-height: 1;

  &::after {
    border: none;
  }
}

.avatar-img {
  width: 64px;
  height: 64px;
  border-radius: 50%;
}

.avatar-blank {
  position: relative;
  width: 64px;
  height: 64px;
  border-radius: 50%;
  background: #F2E5D7;
  overflow: hidden;
}

.avatar-blank-head {
  position: absolute;
  top: 13px;
  left: 22px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #D2B9A1;
}

.avatar-blank-body {
  position: absolute;
  top: 38px;
  left: 14px;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: #D2B9A1;
}

.profile-meta {
  flex: 1;
  min-width: 0;
}

.remove-avatar-link {
  display: inline-block;
  margin-top: 4px;
  font-size: 13px;
  color: #9C8A7A;
}

.profile-name {
  font-size: 18px;
  font-weight: 700;
  color: #3B281B;
  margin-bottom: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.toggle-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 11px 0;
  border-top: 1px solid #EFE4D8;
}

.session-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 11px 0;
  border-bottom: 1px solid #EFE4D8;
}

.session-row:last-child {
  border-bottom: none;
}
</style>
