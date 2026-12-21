<template>
  <view class="qyd-card qyd-scenic-card">
    <image src="/static/images/invite-meadow.png" mode="aspectFill" class="qyd-scenic-bg" />
    <view class="qyd-scenic-content">
      <view class="qyd-row-inline" style="margin-bottom: 6px">
        <image src="/static/icons/shield.png" class="qyd-icon-md" />
        <view class="qyd-title" style="margin-bottom: 0">轻一点 · 温和记录日常</view>
      </view>
      <view class="qyd-subtitle">
        以生活习惯记录为基础，支持可选体重观察、长期趋势回顾与私人文字历程。没有断签惩罚，也没有焦虑倒数。
      </view>

      <view class="qyd-banner">
        <text class="qyd-prewrap">
          隐私说明（版本 {{ policyVersion }}）：仅在您主动登录后存储记录；不默认索取手机号、头像或真实姓名；可随时导出全部数据或删除账户（加密备份保留目标 14 日，删除抑制标识独立保管）。
        </text>
      </view>

      <view v-if="platform === 'mp-weixin'">
        <view class="qyd-row" style="margin-bottom: 12px" @click="accepted = !accepted">
          <text class="qyd-muted">
            {{ accepted ? '☑' : '☐' }} 我已阅读并同意上述隐私说明
          </text>
        </view>
        <button class="qyd-btn qyd-btn--full" :disabled="submitting" @click="handleWechatLogin">
          {{ submitting ? '正在登录...' : '微信登录 / 注册' }}
        </button>
      </view>

      <view v-else>
        <view class="qyd-muted" style="margin-bottom: 12px">
          手机网页版与微信小程序共享同一份服务器数据，请通过微信小程序输入配对码完成连接。
        </view>
        <button class="qyd-btn qyd-btn--full" @click="goPairPage">前往小程序配对登录</button>
      </view>

      <view v-if="devAuthEnabled" class="dev-box">
        <view class="qyd-muted" style="margin-bottom: 8px">
          本地开发调试入口（生产环境已禁用，仅用于本地预览联调）：
        </view>
        <input
          v-model="devUserKey"
          class="qyd-input"
          placeholder="输入本地调试标识（如 demo_user_1）"
          style="margin-bottom: 8px"
        />
        <button
          class="qyd-btn qyd-btn--secondary qyd-btn--full"
          :disabled="submitting"
          @click="handleDevLogin"
        >
          进入本地预览体验
        </button>
      </view>

      <view v-if="errorMsg" class="qyd-banner qyd-banner--warn" style="margin-top: 10px">
        {{ errorMsg }}
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { loginWithDevMock, loginWithWeChat, sessionState } from '../stores/session'
import { getRuntimePlatform } from '../utils/platform'

const emit = defineEmits<{
  (e: 'authenticated'): void
}>()

const platform = getRuntimePlatform()
const accepted = ref(false)
const submitting = ref(false)
const errorMsg = ref('')
const devUserKey = ref('demo_user_1')

const policyVersion = computed(() => sessionState.meta?.privacy_policy_version || '2026-12-v1')
const devAuthEnabled = computed(() => Boolean(sessionState.meta?.dev_auth_enabled))

async function handleWechatLogin() {
  if (!accepted.value) {
    errorMsg.value = '请先勾选确认隐私说明后再登录'
    return
  }
  submitting.value = true
  errorMsg.value = ''
  try {
    await loginWithWeChat(policyVersion.value)
    emit('authenticated')
  } catch (err: any) {
    errorMsg.value = err?.message || '登录失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}

async function handleDevLogin() {
  if (!devUserKey.value.trim()) {
    errorMsg.value = '请输入本地调试标识'
    return
  }
  submitting.value = true
  errorMsg.value = ''
  try {
    await loginWithDevMock(devUserKey.value.trim(), policyVersion.value)
    emit('authenticated')
  } catch (err: any) {
    errorMsg.value = err?.message || '本地调试登录失败'
  } finally {
    submitting.value = false
  }
}

function goPairPage() {
  uni.navigateTo({ url: '/pages/pair/index' })
}
</script>

<style scoped lang="scss">
.dev-box {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed #E4D4C3;
}
</style>
