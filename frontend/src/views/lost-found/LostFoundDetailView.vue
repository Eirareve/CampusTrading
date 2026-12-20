<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { CheckCircle2 } from 'lucide-vue-next'
import { fetchLostFoundDetail, resolveLostFoundItem, ITEM_TYPE_LABEL } from '@/api/lostFound'
import ConversationContactButton from '@/components/ConversationContactButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { useAuthStore } from '@/stores/auth'
import { formatUtcToLocal } from '@/utils/format'

const route = useRoute()
const auth = useAuthStore()

const loading = ref(true)
const loadError = ref('')
const resolving = ref(false)
const item = ref(null)

const itemTypeLabel = computed(() =>
  item.value ? ITEM_TYPE_LABEL[item.value.item_type] : '--'
)

const isFound = computed(() => item.value?.item_type === 'found')

const canManage = computed(() =>
  auth.isLoggedIn &&
  item.value?.publisher_id === auth.userInfo?.id &&
  ['searching', 'unclaimed'].includes(item.value?.status)
)

const actionLabel = computed(() => isFound.value ? '确认已归还' : '标记已找回')

const actionHint = computed(() => {
  if (!item.value) return ''
  return isFound.value
    ? '请确认物品已归还。完结后会隐藏联系方式。'
    : '物品已找回后，可将该信息标记为已完结。'
})

watch(() => [route.params.id, auth.isLoggedIn], async ([id], _previous, onCleanup) => {
  let cancelled = false
  onCleanup(() => { cancelled = true })
  loading.value = true
  loadError.value = ''
  item.value = null
  try {
    const detail = await fetchLostFoundDetail(id)
    if (!cancelled) item.value = detail
  } catch (err) {
    if (!cancelled) {
      loadError.value = err.response?.status === 404
        ? '该信息不存在或已被删除'
        : '无法加载详情，请刷新后重试'
    }
  } finally {
    if (!cancelled) loading.value = false
  }
}, { immediate: true })

async function handleResolve() {
  if (!canManage.value || resolving.value) return
  const itemId = item.value.id

  try {
    await ElMessageBox.confirm(actionHint.value, actionLabel.value, {
      confirmButtonText: '确认完结',
      cancelButtonText: '再想想',
      type: 'info',
    })
  } catch {
    return // 用户取消
  }

  resolving.value = true
  try {
    const resolved = await resolveLostFoundItem(itemId)
    if (item.value?.id === itemId) item.value = resolved
    ElMessage.success('该信息已完结')
  } catch {
    // 请求封装已显示后端返回的错误。
  } finally {
    resolving.value = false
  }
}

</script>

<template>
  <div class="ct-page detail-page">
    <PageHeader
      :back="{ to: '/lost-found', label: '信息大厅' }"
      title="失物 / 寻物详情"
      description="核对物品特征，确认后联系发布者认领或归还。"
    >
      <template #meta>
        <span class="ct-mono">编号 #{{ route.params.id }}</span>
      </template>
    </PageHeader>

    <section v-loading="loading" class="ct-panel">
      <template v-if="item">
        <div class="ct-panel__body">
          <div class="detail-head">
            <span
              :class="['detail-type', item.item_type === 'lost' ? 'detail-type--lost' : 'detail-type--found']"
            >
              {{ itemTypeLabel }}
            </span>
            <StatusTag type="lost_found" :status="item.status" size="small" />
          </div>

          <div v-if="item.image_url" class="detail-image">
            <img :src="item.image_url" :alt="item.item_name" />
          </div>

          <h2 class="detail-name">{{ item.item_name }}</h2>

          <div class="ct-kv detail-kv">
            <div class="ct-kv__row">
              <span class="ct-kv__label">信息类型</span>
              <span class="ct-kv__value">{{ itemTypeLabel }}</span>
            </div>
            <div class="ct-kv__row">
              <span class="ct-kv__label">{{ isFound ? '拾取地点' : '丢失地点' }}</span>
              <span class="ct-kv__value">{{ item.location }}</span>
            </div>
            <div class="ct-kv__row">
              <span class="ct-kv__label">详细描述</span>
              <span class="ct-kv__value detail-desc">{{ item.description }}</span>
            </div>
            <div class="ct-kv__row">
              <span class="ct-kv__label">联系方式</span>
              <span class="ct-kv__value ct-num">
                {{ item.status === 'resolved' ? '信息已隐藏' : item.contact_info || '登录后可查看' }}
              </span>
            </div>
            <div class="ct-kv__row">
              <span class="ct-kv__label">发布者</span>
              <span class="ct-kv__value">{{ item.publisher_nickname }}</span>
            </div>
            <div class="ct-kv__row">
              <span class="ct-kv__label">发布时间</span>
              <span class="ct-kv__value ct-num">{{ formatUtcToLocal(item.created_at) }}</span>
            </div>
            <div v-if="item.status === 'resolved'" class="ct-kv__row">
              <span class="ct-kv__label">完结时间</span>
              <span class="ct-kv__value ct-num">{{ formatUtcToLocal(item.resolved_at) }}</span>
            </div>
          </div>
        </div>

        <div class="ct-panel__footer detail-actions">
          <router-link to="/lost-found">
            <el-button>返回信息大厅</el-button>
          </router-link>
          <ConversationContactButton
            v-if="item.status !== 'resolved' && String(item.publisher_id) !== String(auth.userInfo?.id)"
            kind="lost_found" :subject-id="item.id"
            :label="auth.isLoggedIn ? '联系发布者' : '登录后联系发布者'"
          />
          <router-link
            v-if="canManage"
            :to="{ name: 'LostFoundEdit', params: { id: item.id } }"
          >
            <el-button>编辑信息</el-button>
          </router-link>
          <el-button
            v-if="canManage"
            type="primary"
            :loading="resolving"
            @click="handleResolve"
          >
            <CheckCircle2 v-if="!resolving" :size="15" :stroke-width="1.5" />
            <span>{{ actionLabel }}</span>
          </el-button>
        </div>
      </template>

      <div v-else-if="loadError" class="ct-panel__body">
        <EmptyState :description="loadError">
          <router-link to="/lost-found">
            <el-button type="primary">返回信息大厅</el-button>
          </router-link>
        </EmptyState>
      </div>
    </section>
  </div>
</template>

<style scoped>
.detail-page {
  max-width: 760px;
  margin: 0 auto;
}

.detail-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.detail-type {
  padding: 2px 8px;
  font-size: var(--ct-font-size-xs);
  font-weight: 500;
  line-height: 1.6;
  border-radius: var(--ct-radius-sm);
  border: 1px solid transparent;
}

.detail-type--lost {
  color: var(--ct-accent);
  background-color: var(--ct-accent-soft);
}

.detail-type--found {
  color: var(--ct-success);
  background-color: var(--ct-bg-subtle);
}

.detail-name {
  font-size: var(--ct-font-size-xl);
  font-weight: 600;
  color: var(--ct-text-primary);
}

.detail-image {
  margin: 14px 0 16px;
  border-radius: var(--ct-radius-md);
  border: 1px solid var(--ct-border);
  overflow: hidden;
}

.detail-image img {
  width: 100%;
  max-height: 320px;
  object-fit: cover;
  display: block;
}

.detail-kv {
  margin-top: 16px;
}

.detail-desc {
  line-height: 1.7;
  white-space: pre-wrap;
}

.detail-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-actions .el-button {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
</style>
