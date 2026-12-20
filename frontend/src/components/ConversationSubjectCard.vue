<script setup>
import { computed } from 'vue'
import { MapPin, PackageSearch } from 'lucide-vue-next'
import StatusTag from '@/components/StatusTag.vue'
import { formatCentsToYuan } from '@/utils/format'
const props = defineProps({ conversation: { type: Object, required: true } })
const isErrand = computed(() => props.conversation.subject_type === 'errand')
const detailLink = computed(() => ({
  name: isErrand.value ? 'ErrandDetail' : 'LostFoundDetail',
  params: { id: props.conversation.subject_id },
}))
</script>

<template>
  <div class="scope-card">
    <img v-if="conversation.subject_image_url" :src="conversation.subject_image_url" alt="失物照片" />
    <div v-else class="scope-icon"><MapPin v-if="isErrand" :size="24" /><PackageSearch v-else :size="24" /></div>
    <div class="scope-content">
      <div class="scope-heading">
        <strong>{{ conversation.subject_title }}</strong>
        <StatusTag :type="conversation.subject_type" :status="conversation.subject_status" size="small" />
      </div>
      <div class="scope-location">
        {{ isErrand ? '跑腿服务' : '失物招领' }}
        <template v-if="conversation.subject_location"> · {{ conversation.subject_location }}</template>
        <template v-if="conversation.subject_end_location"> → {{ conversation.subject_end_location }}</template>
      </div>
      <div v-if="isErrand && conversation.subject_fee_cents" class="scope-fee">
        ¥{{ formatCentsToYuan(conversation.subject_fee_cents) }}
      </div>
    </div>
    <router-link :to="detailLink"><el-button size="small">查看详情</el-button></router-link>
  </div>
</template>

<style scoped>
.scope-card { display: flex; align-items: center; gap: 12px; padding: 12px 18px; border-bottom: 1px solid var(--ct-border); background: var(--ct-bg-subtle); }
.scope-card img, .scope-icon { width: 56px; height: 56px; flex: 0 0 56px; border-radius: 6px; object-fit: cover; }
.scope-icon { display: grid; place-items: center; background: var(--ct-bg-surface); color: var(--ct-accent); }
.scope-content { min-width: 0; flex: 1; }
.scope-heading { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.scope-heading strong { min-width: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.scope-location { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-size: 12px; color: var(--ct-text-secondary); margin-top: 4px; }
.scope-fee { font-size: 13px; color: var(--ct-accent); margin-top: 2px; font-weight: 600; }
</style>
