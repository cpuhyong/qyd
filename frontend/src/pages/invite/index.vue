<template>
  <view class="qyd-page">
    <view class="qyd-card qyd-scenic-card">
      <image src="/static/images/invite-meadow.png" mode="aspectFill" class="qyd-scenic-bg" />
      <view class="qyd-scenic-content">
        <view class="qyd-row-inline" style="margin-bottom: 8px">
          <image src="/static/icons/shield.png" class="qyd-icon-md" />
          <view class="qyd-title" style="margin-bottom: 0">欢迎来到「轻一点」</view>
        </view>
        <view class="qyd-subtitle">
          一份清透、安静、不施压的生活习惯与长期趋势记录工具。公开开放注册，邀请入口仅用于介绍与访问，不关联任何他人的私人资料。
        </view>

        <view v-if="sourceTag" class="qyd-banner">
          来自通用邀请入口（来源标识：{{ sourceTag }}）。邀请关系不会向任何人开放您的记录权限。
        </view>

        <view class="feature-list">
          <view class="feature-item">• 每日记录可选体重、习惯勾选、心情与简短笔记，不称重也能保存</view>
          <view class="feature-item">• 无断签惩罚，未记录日期留空、不记零、不补造数据</view>
          <view class="feature-item">• 成年用户可自选设定、暂停或取消体重参考目标；未成年仅启用生活习惯模式</view>
          <view class="feature-item">• 独立私人文字日记，可随时导出数据或永久删除账户</view>
        </view>

        <button class="qyd-btn qyd-btn--full" style="margin-top: 16px" @click="enterApp">
          {{ platform === 'mp-weixin' ? '进入轻一点' : '前往连接小程序账户' }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import { saveInviteSourceTag } from '../../stores/session'
import { getRuntimePlatform } from '../../utils/platform'

const platform = getRuntimePlatform()
const sourceTag = ref('')

onLoad((query?: Record<string, any>) => {
  const raw = String(query?.src || query?.scene || '').trim()
  let parsed = raw
  if (raw.startsWith('src=')) {
    parsed = raw.slice(4)
  }
  if (/^[A-Za-z0-9_-]{1,48}$/.test(parsed)) {
    sourceTag.value = parsed
    saveInviteSourceTag(parsed)
  }
})

function enterApp() {
  if (platform === 'mp-weixin') {
    uni.switchTab({ url: '/pages/today/index' })
  } else {
    uni.navigateTo({ url: '/pages/pair/index' })
  }
}
</script>

<style scoped lang="scss">
.feature-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 14px;
  color: #563F2E;
  background: rgba(252, 248, 243, 0.92);
  padding: 12px 14px;
  border-radius: 14px;
}
</style>
