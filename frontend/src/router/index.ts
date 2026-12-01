import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import RetestPickupView from '@/views/RetestPickupView.vue'
import WarningCenterView from '@/views/WarningCenterView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 专用手机页：样瓶复测领取单（静态路由优先于 /:moduleKey 动态路由）
    { path: '/retest_pickup', name: 'retest-pickup', component: RetestPickupView },
    // 预警阈值页升级为「阈值配置 + 告警复核」中心，使用样瓶复测领取单办理复核
    { path: '/warning', name: 'warning-center', component: WarningCenterView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
