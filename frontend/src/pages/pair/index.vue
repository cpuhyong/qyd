<template>
  <view class="qyd-page">
    <view class="qyd-card">
      <view class="qyd-title">连接微信小程序账户</view>
      <view class="qyd-subtitle">
        手机网页版与微信小程序共享同一份服务器数据，不创建独立本地网页账户。请在已登录的「轻一点」微信小程序中进入「我的 → 配对手机网页版」，输入下方配对码确认。
      </view>

      <view v-if="errorMsg" class="qyd-banner qyd-banner--warn">{{ errorMsg }}</view>
      <view v-if="statusMsg" class="qyd-banner">{{ statusMsg }}</view>

      <view v-if="pairing" class="code-panel">
        <view class="qyd-muted">单次短效配对码（仅本浏览器可凭私有凭证领取）</view>
        <view class="pair-code">{{ pairing.pairing_code }}</view>
        <view class="qyd-muted">
          设备标签：{{ pairing.device_label }} · 有效至 {{ pairing.expires_at.slice(11, 19) }} UTC
        </view>
        <view class="qyd-row" style="margin-top: 14px; justify-content: center; gap: 10px">
          <button class="qyd-btn qyd-btn--secondary" @click="pollClaimOnce">立即检查状态</button>
          <button class="qyd-btn qyd-btn--ghost" @click="cancelPairing">取消本次配对</button>
        </view>
      </view>

      <view v-else>
        <button class="qyd-btn qyd-btn--full" :disabled="creating" @click="startPairing">
          {{ creating ? '生成配对码中...' : '生成新的配对码' }}
        </button>
      </view>
    </view>

    <view class="qyd-card">
      <view class="qyd-title">还没有小程序账户？</view>
      <view class="qyd-muted" style="margin-bottom: 10px">
        请先打开「轻一点」微信小程序完成登录，随后即可随时配对手机网页版使用。
      </view>
      <button class="qyd-btn qyd-btn--ghost qyd-btn--full" @click="goInviteIntro">
        查看「轻一点」产品介绍
      </button>
    </view>
  </view>
</template>

<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { onHide, onShow } from '@dcloudio/uni-app'
import { sessionState } from '../../stores/session'
import { ApiError, apiRequest, setCsrfToken } from '../../utils/api'
import { getDefaultDeviceLabel } from '../../utils/platform'

interface PairingSession {
  pairing_id: string
  pairing_code: string
  claim_secret: string
  device_label: string
  expires_at: string
}

const pairing = ref<PairingSession | null>(null)
const creating = ref(false)
const statusMsg = ref('')
const errorMsg = ref('')
let pollTimer: ReturnType<typeof setInterval> | null = null

onShow(() => {
  if (!pairing.value) {
    void startPairing()
  }
})

onHide(() => {
  stopPolling()
})

onUnmounted(() => {
  stopPolling()
})

function stopPolling() {
  if (pollTimer !== null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function startPairing() {
  stopPolling()
  creating.value = true
  errorMsg.value = ''
  statusMsg.value = ''
  try {
    pairing.value = await apiRequest<PairingSession>('/auth/pairings', {
      method: 'POST',
      data: {
        device_label: getDefaultDeviceLabel('h5'),
      },
    })
    statusMsg.value = '等待微信小程序确认配对...'
    // Gentle 3-second polling respectful of backend rate limits
    pollTimer = setInterval(() => {
      void pollClaimOnce()
    }, 3000)
  } catch (err: any) {
    errorMsg.value = err?.message || '生成配对码失败，请稍后重试'
  } finally {
    creating.value = false
  }
}

async function pollClaimOnce() {
  if (!pairing.value) return
  try {
    const res = await apiRequest<{
      status: 'pending' | 'claimed'
      csrf_token?: string
      user?: any
    }>(`/auth/pairings/${pairing.value.pairing_id}/claim`, {
      method: 'POST',
      data: {
        claim_secret: pairing.value.claim_secret,
      },
    })
    if (res.status === 'claimed' && res.user) {
      stopPolling()
      if (res.csrf_token) {
        setCsrfToken(res.csrf_token)
      }
      sessionState.user = res.user
      pairing.value = null
      statusMsg.value = '配对成功，正在进入今日记录...'
      uni.switchTab({ url: '/pages/today/index' })
    }
  } catch (err) {
    if (err instanceof ApiError && (err.status === 410 || err.status === 404)) {
      stopPolling()
      pairing.value = null
      errorMsg.value = err.message || '配对码已过期或失效，请重新生成'
    } else if (err instanceof ApiError && err.status === 429) {
      stopPolling()
      errorMsg.value = '轮询过于频繁，请稍候点击“立即检查状态”'
    }
  }
}

async function cancelPairing() {
  stopPolling()
  if (!pairing.value) return
  const current = pairing.value
  pairing.value = null
  try {
    await apiRequest(`/auth/pairings/${current.pairing_id}/cancel`, {
      method: 'POST',
      data: { claim_secret: current.claim_secret },
    })
    statusMsg.value = '已取消本次配对请求'
  } catch {
    statusMsg.value = '已取消本次配对请求'
  }
}

function goInviteIntro() {
  uni.navigateTo({ url: '/pages/invite/index' })
}
</script>

<style scoped lang="scss">
.code-panel {
  text-align: center;
  background: #F4F9FF;
  border: 1px solid #DFECFD;
  border-radius: 16px;
  padding: 20px 14px;
}

.pair-code {
  font-size: 34px;
  font-weight: 700;
  letter-spacing: 8px;
  color: #1E6BF1;
  margin: 12px 0;
}
</style>
