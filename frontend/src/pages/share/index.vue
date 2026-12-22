<template>
  <view class="qyd-page">
    <view class="qyd-card">
      <view class="qyd-row-inline" style="margin-bottom: 6px">
        <image src="/static/icons/action-share.png" class="qyd-icon-md" />
        <view class="qyd-title" style="margin-bottom: 0">制作当次分享图片</view>
      </view>
      <view class="qyd-banner qyd-banner--warn">
        隐私提示：海报仅在您本机生成当次静态快照，不建立服务端公开分享正文库，也不会关联您的私人账户或同步后续修改。默认隐藏体重、目标与日期；已保存或转发的图片无法远程收回，请先确认预览再生成。
      </view>

      <view v-if="recentJournals.length > 0" style="margin-bottom: 10px">
        <view class="qyd-muted" style="margin-bottom: 6px">从近期日记选一段（选填）：</view>
        <view class="qyd-chip-group">
          <view v-for="j in recentJournals" :key="j.id" class="qyd-chip" @click="pickJournalSnippet(j)">
            {{ j.entry_date }} · {{ (j.title || j.content).slice(0, 10) }}
          </view>
        </view>
      </view>

      <textarea v-model="posterOptions.text" class="qyd-textarea" maxlength="240" placeholder="输入想分享的一段文字（仅本次快照使用）"
        style="margin-bottom: 10px" />

      <view class="qyd-muted" style="margin-bottom: 6px">选择主题风格：</view>
      <view class="qyd-chip-group" style="margin-bottom: 12px">
        <view v-for="theme in POSTER_THEMES" :key="theme.id" class="qyd-chip"
          :class="{ 'qyd-chip--active': posterOptions.themeId === theme.id }"
          @click="posterOptions.themeId = theme.id">
          {{ theme.name }}
        </view>
      </view>

      <view class="qyd-muted" style="margin-bottom: 6px">
        以下信息默认全部隐藏，仅在您主动开启时显示：
      </view>
      <view class="qyd-chip-group" style="margin-bottom: 12px">
        <view class="qyd-chip" :class="{ 'qyd-chip--active': posterOptions.includeNickname }"
          @click="posterOptions.includeNickname = !posterOptions.includeNickname">
          {{ posterOptions.includeNickname ? '☑ 显示昵称' : '☐ 隐藏昵称' }}
        </view>
        <view class="qyd-chip" :class="{ 'qyd-chip--active': posterOptions.includeDate }"
          @click="posterOptions.includeDate = !posterOptions.includeDate">
          {{ posterOptions.includeDate ? '☑ 显示日期' : '☐ 隐藏日期' }}
        </view>
        <view v-if="latestWeightKg" class="qyd-chip" :class="{ 'qyd-chip--active': posterOptions.includeWeight }"
          @click="posterOptions.includeWeight = !posterOptions.includeWeight">
          {{ posterOptions.includeWeight ? '☑ 显示体重' : '☐ 隐藏体重' }}
        </view>
        <view v-if="adultGoalKg" class="qyd-chip" :class="{ 'qyd-chip--active': posterOptions.includeGoal }"
          @click="posterOptions.includeGoal = !posterOptions.includeGoal">
          {{ posterOptions.includeGoal ? '☑ 显示目标' : '☐ 隐藏目标' }}
        </view>
      </view>

      <!-- Live preview before generating -->
      <view class="preview-shell" :style="{ backgroundColor: preview.theme.bg }">
        <view class="preview-card" :style="{ backgroundColor: preview.theme.cardBg }">
          <view class="preview-bar" :style="{ backgroundColor: preview.theme.accent }" />
          <view class="preview-brand" :style="{ color: preview.theme.accent }">轻一点</view>
          <view class="preview-body qyd-prewrap" :style="{ color: preview.theme.text }">
            {{ preview.lines.join('\n') }}
          </view>
          <view class="preview-artwork-wrap">
            <image :src="preview.theme.imagePath" mode="aspectFill" class="preview-artwork" />
          </view>
          <view v-if="preview.optionalMetricLine" class="preview-metric" :style="{ color: preview.theme.accent }">
            {{ preview.optionalMetricLine }}
          </view>
          <view v-if="preview.metaLine" class="preview-meta" :style="{ color: preview.theme.muted }">
            {{ preview.metaLine }}
          </view>
          <view class="preview-footer" :style="{ color: preview.theme.muted }">
            {{ preview.footerNotice }}
          </view>
        </view>
      </view>

      <button class="qyd-btn qyd-btn--full" style="margin-top: 12px" @click="generatePosterImage">
        确认预览并生成分享图片
      </button>

      <view v-if="generatedImageUrl" style="margin-top: 12px">
        <view class="qyd-banner">
          图片已在本机生成。基础分享方式为保存图片后自行发布；直接分享至朋友圈需在微信后台与真机核实资格后启用。
        </view>
        <image :src="generatedImageUrl" mode="widthFix" class="generated-img" />
        <button class="qyd-btn qyd-btn--secondary qyd-btn--full" style="margin-top: 8px" @click="saveGeneratedPoster">
          保存图片到本地
        </button>
      </view>

      <view v-if="posterNotice" class="qyd-banner" style="margin-top: 10px">
        {{ posterNotice }}
      </view>

      <!-- Offscreen canvas for Mini Program export -->
      <!-- #ifdef MP-WEIXIN -->
      <canvas canvas-id="qydSharePosterCanvas" id="qydSharePosterCanvas" class="offscreen-canvas" />
      <!-- #endif -->
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance, reactive, ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { refreshCurrentUser, sessionState } from '../../stores/session'
import { apiRequest } from '../../utils/api'
import { getHkToday } from '../../utils/date'
import { getRuntimePlatform } from '../../utils/platform'
import {
  POSTER_THEMES,
  buildPosterPreview,
  createDefaultSharePosterOptions,
  renderSharePosterToCanvas,
} from '../../utils/poster'

interface JournalSnippet {
  id: string
  entry_date: string
  title: string | null
  content: string
}

const posterOptions = reactive(createDefaultSharePosterOptions())
const recentJournals = ref<JournalSnippet[]>([])
const latestWeightKg = ref<string | null>(null)
const adultGoalKg = ref<string | null>(null)
const generatedImageUrl = ref('')
const posterNotice = ref('')
const instance = getCurrentInstance()

const preview = computed(() =>
  buildPosterPreview({
    ...posterOptions,
    nickname: sessionState.user?.nickname || '轻一点记录者',
    date: posterOptions.date || getHkToday(),
    weightKg: latestWeightKg.value,
    goalKg: adultGoalKg.value,
  }),
)

onShow(() => {
  void loadShareContext()
})

async function loadShareContext() {
  const user = await refreshCurrentUser()
  if (!user) return

  posterOptions.nickname = user.nickname || null
  posterOptions.date = getHkToday()

  try {
    const [journals, entries, goals] = await Promise.all([
      apiRequest<JournalSnippet[]>('/journals?limit=5'),
      apiRequest<{ weight_kg: string | null }[]>('/entries'),
      apiRequest<{ goals_enabled: boolean; active_goal: { target_weight_kg: string } | null }>(
        '/goals',
      ),
    ])
    recentJournals.value = journals
    const measured = entries.find((e) => e.weight_kg !== null)
    latestWeightKg.value = measured ? measured.weight_kg : null
    adultGoalKg.value =
      goals.goals_enabled && goals.active_goal ? goals.active_goal.target_weight_kg : null
  } catch {
    // Share page remains usable for custom text even if fetch fails
  }
}

function pickJournalSnippet(j: JournalSnippet) {
  posterOptions.text = j.content.slice(0, 220)
  posterOptions.date = j.entry_date
}

function loadBrowserImage(src: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    if (typeof Image === 'undefined') {
      resolve(null)
      return
    }
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => resolve(img)
    img.onerror = () => resolve(null)
    img.src = src
  })
}

async function generatePosterImage() {
  posterNotice.value = ''
  const platform = getRuntimePlatform()
  const finalOptions = {
    ...posterOptions,
    nickname: sessionState.user?.nickname || '轻一点记录者',
    date: posterOptions.date || getHkToday(),
    weightKg: latestWeightKg.value,
    goalKg: adultGoalKg.value,
  }
  const p = buildPosterPreview(finalOptions)

  if (platform === 'h5' && typeof document !== 'undefined') {
    const canvas = document.createElement('canvas')
    canvas.width = 750
    canvas.height = 1080
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      posterNotice.value = '当前浏览器不支持 Canvas 绘图'
      return
    }
    const themeImage = await loadBrowserImage(p.theme.imagePath)
    renderSharePosterToCanvas(ctx, finalOptions, 750, 1080, themeImage)
    generatedImageUrl.value = canvas.toDataURL('image/png')
    return
  }

  // Mini Program canvas rendering (matches preview layout including themed middle artwork)
  const ctx = uni.createCanvasContext('qydSharePosterCanvas', instance?.proxy)
  ctx.setFillStyle(p.theme.bg)
  ctx.fillRect(0, 0, 375, 540)
  ctx.setFillStyle(p.theme.cardBg)
  ctx.fillRect(22, 22, 331, 496)
  ctx.setFillStyle(p.theme.accent)
  ctx.fillRect(42, 44, 34, 4)
  ctx.setFontSize(16)
  ctx.fillText('轻一点', 42, 74)
  ctx.setFillStyle(p.theme.text)
  ctx.setFontSize(16)
  let y = 112
  for (const line of p.lines) {
    ctx.fillText(line, 42, y)
    y += 26
  }
  const imgTop = Math.max(y + 8, 200)
  const imgH = Math.max(115, Math.min(155, 420 - imgTop))
  ctx.drawImage(p.theme.imagePath, 42, imgTop, 291, imgH)
  if (p.optionalMetricLine) {
    ctx.setFillStyle(p.theme.accent)
    ctx.setFontSize(13)
    ctx.fillText(p.optionalMetricLine, 42, 448)
  }
  if (p.metaLine) {
    ctx.setFillStyle(p.theme.muted)
    ctx.setFontSize(12)
    ctx.fillText(p.metaLine, 42, 472)
  }
  ctx.setFillStyle(p.theme.muted)
  ctx.setFontSize(11)
  ctx.fillText(p.footerNotice, 42, 496)
  ctx.draw(false, () => {
    uni.canvasToTempFilePath(
      {
        canvasId: 'qydSharePosterCanvas',
        success: (res) => {
          generatedImageUrl.value = res.tempFilePath
        },
        fail: () => {
          posterNotice.value = '生成图片失败，请稍后重试'
        },
      },
      instance?.proxy,
    )
  })
}

function saveGeneratedPoster() {
  if (!generatedImageUrl.value) return
  if (getRuntimePlatform() === 'h5' && typeof document !== 'undefined') {
    const link = document.createElement('a')
    link.href = generatedImageUrl.value
    link.download = `qingyidian-share-${getHkToday()}.png`
    link.click()
    posterNotice.value = '已触发浏览器下载，若微信内置浏览器拦截下载，请长按上方图片保存。'
    return
  }

  uni.saveImageToPhotosAlbum({
    filePath: generatedImageUrl.value,
    success: () => {
      posterNotice.value = '已保存到手机相册'
    },
    fail: () => {
      posterNotice.value = '保存相册未授权或失败，请检查相册权限后重试'
    },
  })
}
</script>

<style scoped lang="scss">
.preview-shell {
  padding: 16px;
  border-radius: 14px;
}

.preview-card {
  padding: 20px;
  border-radius: 12px;
  min-height: 220px;
  display: flex;
  flex-direction: column;
}

.preview-bar {
  width: 34px;
  height: 4px;
  border-radius: 2px;
  margin-bottom: 10px;
}

.preview-brand {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 14px;
}

.preview-body {
  font-size: 16px;
  line-height: 1.7;
  margin-bottom: 14px;
}

.preview-artwork-wrap {
  width: 100%;
  border-radius: 14px;
  overflow: hidden;
  margin-bottom: 16px;
}

.preview-artwork {
  display: block;
  width: 100%;
  height: 156px;
}

.preview-metric {
  font-size: 13px;
  font-weight: 500;
  margin-bottom: 6px;
}

.preview-meta {
  font-size: 12px;
  margin-bottom: 6px;
}

.preview-footer {
  font-size: 11px;
}

.generated-img {
  width: 100%;
  border-radius: 12px;
  border: 1px solid #E5E2DA;
}

.offscreen-canvas {
  position: fixed;
  left: -9999px;
  top: -9999px;
  width: 375px;
  height: 540px;
}
</style>
