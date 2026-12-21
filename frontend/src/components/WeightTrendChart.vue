<template>
  <view class="chart-wrap">
    <view v-if="!hasAnyWeight" class="chart-empty">
      所选时间范围内暂无体重测量记录（未记录日期留空，不补造或记零）。
    </view>
    <view v-else>
      <canvas
        :id="canvasId"
        :canvas-id="canvasId"
        class="trend-canvas"
        :style="{ width: widthPx + 'px', height: heightPx + 'px' }"
      />
      <view class="legend">
        <text class="legend-item">● 实际测量（缺测留空）</text>
        <text class="legend-item legend-item--avg">— 7日实际均值</text>
        <text v-if="showGoalLine && goalWeightKg" class="legend-item legend-item--goal">
          ┄ 目标参考 {{ goalWeightKg }} kg
        </text>
      </view>
    </view>
  </view>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance, nextTick, onMounted, watch } from 'vue'

export interface TrendPoint {
  date: string
  weight_kg: string | null
  rolling_7d_avg_kg: string | null
  rolling_7d_sample_count: number
}

const props = defineProps<{
  points: TrendPoint[]
  goalWeightKg: string | null
  showGoalLine: boolean
}>()

const canvasId = 'qydTrendCanvas'
const widthPx = 324
const heightPx = 215
const instance = getCurrentInstance()

const hasAnyWeight = computed(() =>
  props.points.some((p) => p.weight_kg !== null || p.rolling_7d_avg_kg !== null),
)

function drawChart() {
  if (!hasAnyWeight.value || props.points.length === 0) return

  const values: number[] = []
  for (const p of props.points) {
    if (p.weight_kg !== null) values.push(Number(p.weight_kg))
    if (p.rolling_7d_avg_kg !== null) values.push(Number(p.rolling_7d_avg_kg))
  }
  if (props.showGoalLine && props.goalWeightKg) {
    values.push(Number(props.goalWeightKg))
  }
  if (values.length === 0) return

  let minVal = Math.min(...values)
  let maxVal = Math.max(...values)
  if (maxVal - minVal < 1) {
    minVal -= 1
    maxVal += 1
  } else {
    const pad = (maxVal - minVal) * 0.15
    minVal -= pad
    maxVal += pad
  }

  const ctx = uni.createCanvasContext(canvasId, instance?.proxy)
  const padL = 42
  const padR = 14
  const padT = 16
  const padB = 28
  const plotW = widthPx - padL - padR
  const plotH = heightPx - padT - padB

  const xOf = (idx: number) =>
    props.points.length <= 1
      ? padL + plotW / 2
      : padL + (idx / (props.points.length - 1)) * plotW
  const yOf = (val: number) => padT + ((maxVal - val) / (maxVal - minVal)) * plotH

  ctx.clearRect(0, 0, widthPx, heightPx)
  ctx.setFillStyle('#FCF9F5')
  ctx.fillRect(0, 0, widthPx, heightPx)

  // Horizontal grid lines & Y axis labels
  ctx.setStrokeStyle('#EFE5D9')
  ctx.setLineWidth(1)
  ctx.setFontSize(10)
  ctx.setFillStyle('#7D6857')
  for (let i = 0; i <= 3; i += 1) {
    const ratio = i / 3
    const y = padT + ratio * plotH
    const labelVal = maxVal - ratio * (maxVal - minVal)
    ctx.beginPath()
    ctx.moveTo(padL, y)
    ctx.lineTo(widthPx - padR, y)
    ctx.stroke()
    ctx.fillText(labelVal.toFixed(1), 4, y + 4)
  }

  // Optional goal reference line (adult mode only, user toggleable)
  if (props.showGoalLine && props.goalWeightKg) {
    const gy = yOf(Number(props.goalWeightKg))
    ctx.save()
    ctx.setStrokeStyle('#B85A3F')
    ctx.setLineWidth(1.5)
    ctx.setLineDash([5, 4])
    ctx.beginPath()
    ctx.moveTo(padL, gy)
    ctx.lineTo(widthPx - padR, gy)
    ctx.stroke()
    ctx.restore()
  }

  // 7-day rolling mean line (breaks when rolling_7d_avg_kg is null)
  ctx.setStrokeStyle('#C28A5B')
  ctx.setLineWidth(2)
  let inRollingSegment = false
  props.points.forEach((p, idx) => {
    if (p.rolling_7d_avg_kg === null) {
      if (inRollingSegment) {
        ctx.stroke()
        inRollingSegment = false
      }
      return
    }
    const x = xOf(idx)
    const y = yOf(Number(p.rolling_7d_avg_kg))
    if (!inRollingSegment) {
      ctx.beginPath()
      ctx.moveTo(x, y)
      inRollingSegment = true
    } else {
      ctx.lineTo(x, y)
    }
  })
  if (inRollingSegment) {
    ctx.stroke()
  }

  // Actual measurement segments — strictly break across missing days (never fabricate or zero-fill)
  ctx.setStrokeStyle('#8B5E3C')
  ctx.setLineWidth(2.2)
  let inActualSegment = false
  props.points.forEach((p, idx) => {
    if (p.weight_kg === null) {
      if (inActualSegment) {
        ctx.stroke()
        inActualSegment = false
      }
      return
    }
    const x = xOf(idx)
    const y = yOf(Number(p.weight_kg))
    if (!inActualSegment) {
      ctx.beginPath()
      ctx.moveTo(x, y)
      inActualSegment = true
    } else {
      ctx.lineTo(x, y)
    }
  })
  if (inActualSegment) {
    ctx.stroke()
  }

  // Actual measurement dots
  ctx.setFillStyle('#8B5E3C')
  props.points.forEach((p, idx) => {
    if (p.weight_kg === null) return
    const x = xOf(idx)
    const y = yOf(Number(p.weight_kg))
    ctx.beginPath()
    ctx.arc(x, y, 3.6, 0, Math.PI * 2)
    ctx.fill()
  })

  // X axis first and last date labels
  ctx.setFillStyle('#7D6857')
  ctx.setFontSize(10)
  const firstDate = props.points[0].date.slice(5)
  const lastDate = props.points[props.points.length - 1].date.slice(5)
  ctx.fillText(firstDate, padL, heightPx - 8)
  ctx.fillText(lastDate, widthPx - padR - 34, heightPx - 8)

  ctx.draw()
}

onMounted(() => {
  void nextTick(drawChart)
})

watch(
  () => [props.points, props.goalWeightKg, props.showGoalLine],
  () => {
    void nextTick(drawChart)
  },
  { deep: true },
)
</script>

<style scoped lang="scss">
.chart-wrap {
  width: 100%;
  overflow-x: auto;
}

.chart-empty {
  padding: 24px 12px;
  text-align: center;
  font-size: 13px;
  color: #7D6857;
  background: #FCF9F5;
  border-radius: 14px;
}

.trend-canvas {
  display: block;
  margin: 0 auto;
  border-radius: 14px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 10px;
  font-size: 12px;
  color: #8B5E3C;
}

.legend-item--avg {
  color: #B47949;
}

.legend-item--goal {
  color: #B85A3F;
}
</style>
