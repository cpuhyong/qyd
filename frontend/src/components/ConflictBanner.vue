<template>
  <view v-if="message" class="qyd-banner qyd-banner--warn">
    <view style="font-weight: 600; margin-bottom: 6px">检测到版本冲突（未覆盖服务器数据）</view>
    <view style="margin-bottom: 10px">{{ message }}</view>
    <button class="qyd-btn qyd-btn--secondary" @click="emit('reload')">
      加载服务器最新版本
    </button>
  </view>
</template>

<script setup lang="ts">
defineProps<{
  message: string
}>()

const emit = defineEmits<{
  (e: 'reload'): void
}>()
</script>
