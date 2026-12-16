<script setup lang="ts">
import { onLaunch, onShow } from '@dcloudio/uni-app'
import { bootstrapSession, refreshCurrentUser } from './stores/session'

onLaunch(() => {
  void bootstrapSession()
})

onShow(() => {
  void refreshCurrentUser()
})
</script>

<style lang="scss">
@import './styles/global.scss';
</style>
