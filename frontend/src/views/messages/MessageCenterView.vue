<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, ChevronLeft, ChevronRight, ImagePlus, MessageCircle, RefreshCw, Send } from 'lucide-vue-next'
import PageHeader from '@/components/PageHeader.vue'
import MessageImage from '@/components/MessageImage.vue'
import ConversationSubjectCard from '@/components/ConversationSubjectCard.vue'
import ConversationProductCard from '@/components/ConversationProductCard.vue'
import {
  fetchConversation, fetchConversations, fetchMessages, markMessagesRead, sendImage, sendMessage,
} from '@/api/message'
import { useAuthStore } from '@/stores/auth'
import { useMessageStore } from '@/stores/message'
import { compareMessageIds, mergeLatestPage, mergeMessages } from '@/utils/message-history'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const messageStore = useMessageStore()
const conversationId = computed(() => String(route.params.id || ''))
const conversations = ref([])
const listPage = ref(1)
const listTotal = ref(0)
const listBusy = ref(false)
const listError = ref('')
const selected = ref(null)
const productRefreshKey = ref(0)
const messages = ref([])
const cursor = ref(null)
const busy = ref(false)
const olderBusy = ref(false)
const sending = ref(false)
const chatError = ref('')
const draft = ref('')
const fileInput = ref(null)
const pendingImage = ref(null)
const pendingPreview = ref('')
const imageSending = ref(false)
const canChooseImage = computed(() => Boolean(
  selected.value?.can_send && !sending.value && !imageSending.value,
))
const scrollPane = ref(null)
const pageSize = 20
const silent = { skipErrorToast: true, skipAuthRedirect: true }
let listSequence = 0
let chatGeneration = 0
let chatSequence = 0
let readJob = null
let disposed = false

const maxPages = computed(() => Math.max(1, Math.ceil(listTotal.value / pageSize)))
const socketLabel = computed(() => ({
  online: '实时连接',
  reconnecting: '正在重连',
  connecting: '连接中',
  'auth-required': '请重新登录',
  offline: '离线 · 可手动刷新',
})[messageStore.connection] || '离线')
const ownId = computed(() => String(auth.userInfo?.id || ''))
const canSend = computed(() => Boolean(
  selected.value && selected.value.can_send && draft.value.trim() && !sending.value && !imageSending.value,
))

function subjectLabel(kind) {
  return { product: '二手交易', lost_found: '失物招领', errand: '跑腿服务' }[kind] || '二手交易'
}

function peerRole(item) {
  const ownPublisher = String(item.seller_id) === ownId.value
  if (item.subject_type === 'errand') return ownPublisher ? '接单人' : '发布者'
  if (item.subject_type === 'lost_found') return ownPublisher ? '联系者' : '发布者'
  return ownPublisher ? '买家' : '卖家'
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
  }).format(date)
}

function atBottom() {
  const el = scrollPane.value
  return !el || el.scrollHeight - el.scrollTop - el.clientHeight < 36
}

function scrollBottom() {
  if (scrollPane.value) scrollPane.value.scrollTop = scrollPane.value.scrollHeight
}

function active(generation, id, token) {
  return !disposed && chatGeneration === generation && conversationId.value === id
    && auth.token === token && Boolean(token)
}

async function loadList() {
  if (!auth.token || disposed) return
  const requestId = ++listSequence
  const token = auth.token
  const page = listPage.value
  listBusy.value = true
  listError.value = ''
  try {
    const result = await fetchConversations({ page, page_size: pageSize }, silent)
    if (disposed || requestId !== listSequence || token !== auth.token) return
    conversations.value = result.items || []
    listTotal.value = result.total || 0
    if (page > maxPages.value) {
      listPage.value = maxPages.value
      return
    }
  } catch (error) {
    if (requestId === listSequence && token === auth.token) {
      listError.value = error?.response?.data?.message || '会话列表暂时无法加载'
    }
  } finally {
    if (requestId === listSequence) listBusy.value = false
  }
}

async function markVisibleRead() {
  if (!selected.value || !atBottom() || document.visibilityState !== 'visible' || readJob) return
  const last = messages.value.filter(
    (message) => String(message.sender_id) !== ownId.value && !message.read_at,
  ).at(-1)
  if (!last) return
  const id = conversationId.value
  const token = auth.token
  const generation = chatGeneration
  // Only mark through the newest incoming message actually rendered in this chat.
  const job = Symbol('read')
  readJob = job
  let succeeded = false
  try {
    await markMessagesRead(id, last.id, silent)
    if (!active(generation, id, token)) return
    messages.value = messages.value.map((item) => (
      String(item.sender_id) !== ownId.value && !item.read_at
        && compareMessageIds(item.id, last.id) <= 0
        ? { ...item, read_at: new Date().toISOString() }
        : item
    ))
    succeeded = true
    void messageStore.refreshUnread()
    void loadList()
  } catch {
    // REST remains authoritative; retry on the next refresh or visible scroll.
  } finally {
    if (readJob === job) {
      readJob = null
      if (succeeded) void markVisibleRead()
    }
  }
}

async function refreshChat({ initial = false, forceBottom = false } = {}) {
  const id = conversationId.value
  if (!id || !auth.token || disposed) return
  const generation = chatGeneration
  const requestId = ++chatSequence
  const token = auth.token
  const follow = initial || forceBottom || atBottom()
  if (initial) busy.value = true
  try {
    const [detail, latest] = await Promise.all([
      fetchConversation(id, silent),
      fetchMessages(id, {}, silent),
    ])
    if (!active(generation, id, token) || requestId !== chatSequence) return
    selected.value = detail
    chatError.value = ''
    const combined = mergeLatestPage(messages.value, latest, cursor.value)
    messages.value = combined.items
    cursor.value = combined.cursor
    await nextTick()
    if (!active(generation, id, token)) return
    if (follow || combined.reset) scrollBottom()
    void markVisibleRead()
  } catch (error) {
    if (active(generation, id, token) && requestId === chatSequence) {
      chatError.value = error?.response?.data?.message || '消息暂时无法加载，请重试'
      if ([401, 403, 404].includes(error?.response?.status)) {
        selected.value = null
        messages.value = []
        cursor.value = null
      }
    }
  } finally {
    if (active(generation, id, token) && requestId === chatSequence) busy.value = false
  }
}

async function loadOlder() {
  if (!cursor.value || olderBusy.value || !selected.value) return
  const id = conversationId.value
  const token = auth.token
  const generation = chatGeneration
  const before = cursor.value
  const requestId = chatSequence
  olderBusy.value = true
  try {
    const older = await fetchMessages(id, { before_id: before }, silent)
    if (!active(generation, id, token) || cursor.value !== before || requestId !== chatSequence) return
    const oldHeight = scrollPane.value?.scrollHeight || 0
    const oldTop = scrollPane.value?.scrollTop || 0
    messages.value = mergeMessages(older.items || [], messages.value)
    cursor.value = older.next_before_id || null
    await nextTick()
    if (active(generation, id, token) && scrollPane.value) {
      scrollPane.value.scrollTop = oldTop + scrollPane.value.scrollHeight - oldHeight
    }
  } catch {
    if (active(generation, id, token)) chatError.value = '加载更早消息失败，请重试'
  } finally {
    if (active(generation, id, token)) olderBusy.value = false
  }
}

async function submitMessage() {
  if (!canSend.value) return
  const id = conversationId.value
  const token = auth.token
  const generation = chatGeneration
  const content = draft.value.trim()
  sending.value = true
  chatError.value = ''
  try {
    await sendMessage(id, content)
    if (!active(generation, id, token)) return
    // The server committed. Refresh authoritative history and notify other views.
    if (draft.value.trim() === content) draft.value = ''
    messageStore.invalidate()
    await refreshChat({ forceBottom: true })
  } catch {
    if (active(generation, id, token)) chatError.value = '发送未确认，请先刷新记录再重试'
  } finally {
    if (active(generation, id, token)) sending.value = false
  }
}

function clearImage() {
  if (pendingPreview.value) URL.revokeObjectURL(pendingPreview.value)
  pendingPreview.value = ''
  pendingImage.value = null
}

function chooseImage(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !canChooseImage.value) return
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type) || file.size > 5 * 1024 * 1024) {
    chatError.value = '请选择不超过 5MB 的 JPG、PNG 或 WebP 图片'
    return
  }
  clearImage()
  pendingImage.value = file
  pendingPreview.value = URL.createObjectURL(file)
  chatError.value = ''
}

async function submitImage() {
  if (!pendingImage.value || !canChooseImage.value) return
  const id = conversationId.value
  const token = auth.token
  const generation = chatGeneration
  const file = pendingImage.value
  imageSending.value = true
  chatError.value = ''
  try {
    await sendImage(id, file, silent)
    if (!active(generation, id, token)) return
    clearImage()
    messageStore.invalidate()
    await refreshChat({ forceBottom: true })
  } catch (error) {
    if (active(generation, id, token)) {
      chatError.value = error?.response?.data?.message || '图片发送未确认，请先刷新记录再重试'
    }
  } finally {
    if (active(generation, id, token)) imageSending.value = false
  }
}

function handleComposerEnter(event) {
  if (event.isComposing || event.keyCode === 229 || event.shiftKey || event.ctrlKey || event.altKey || event.metaKey) return
  event.preventDefault()
  void submitMessage()
}

function resetChat() {
  chatGeneration += 1
  chatSequence += 1
  selected.value = null
  messages.value = []
  cursor.value = null
  draft.value = ''
  clearImage()
  imageSending.value = false
  chatError.value = ''
  busy.value = olderBusy.value = sending.value = false
  readJob = null
  if (conversationId.value && auth.token) void refreshChat({ initial: true })
}

function refreshAll() {
  productRefreshKey.value += 1
  void loadList()
  if (conversationId.value) void refreshChat()
  void messageStore.refreshUnread()
}

function onVisible() {
  if (document.visibilityState === 'visible') refreshAll()
}

watch(conversationId, resetChat, { immediate: true })
watch(listPage, loadList)
watch(() => messageStore.revision, () => {
  void loadList()
  if (conversationId.value) void refreshChat()
})
watch(() => auth.token, (next, previous) => {
  if (next === previous) return
  listSequence += 1
  conversations.value = []
  listTotal.value = 0
  listPage.value = 1
  listError.value = ''
  listBusy.value = false
  resetChat()
  if (next) void loadList()
  else void router.replace('/login')
})
onMounted(() => {
  void loadList()
  document.addEventListener('visibilitychange', onVisible)
})
onBeforeUnmount(() => {
  disposed = true
  clearImage()
  listSequence += 1
  chatGeneration += 1
  document.removeEventListener('visibilitychange', onVisible)
})
</script>

<template>
  <div class="ct-page message-page">
    <PageHeader title="消息中心" description="与二手交易、失物招领和跑腿服务的相关同学沟通。">
      <template #actions>
        <el-button :icon="RefreshCw" @click="refreshAll">刷新消息</el-button>
      </template>
    </PageHeader>

    <section class="message-shell" :class="{ 'has-selection': conversationId }">
      <aside class="thread-list" aria-label="会话列表">
        <div class="thread-list__head">
          <h2>全部会话</h2>
          <span class="thread-total">{{ listTotal }}</span>
        </div>
        <div v-loading="listBusy" class="thread-list__body">
          <p v-if="listError" class="message-error">{{ listError }}</p>
          <div v-else-if="!conversations.length && !listBusy" class="empty-thread">
            <MessageCircle :size="30" :stroke-width="1.3" />
            <span>还没有私信会话</span>
            <router-link to="/products">浏览商品</router-link>
          </div>
          <router-link
            v-for="thread in conversations"
            :key="thread.id"
            :to="{ name: 'Messages', params: { id: thread.id } }"
            :class="['thread', { 'is-active': String(thread.id) === conversationId }]"
          >
            <el-avatar :size="40" :src="thread.peer_avatar_url || undefined" class="thread-avatar">
              {{ thread.peer_nickname?.slice(0, 1) || '?' }}
            </el-avatar>
            <div class="thread__main">
              <div class="thread__top">
                <strong>{{ thread.peer_nickname }}</strong>
                <time>{{ formatTime(thread.updated_at) }}</time>
              </div>
              <div class="thread__product">{{ subjectLabel(thread.subject_type) }} · {{ thread.subject_title || thread.product_title }}</div>
              <div class="thread__bottom">
                <span>{{ thread.last_message_preview || '暂无消息' }}</span>
                <span v-if="thread.unread_count" class="unread-pill">{{ thread.unread_count > 99 ? '99+' : thread.unread_count }}</span>
              </div>
            </div>
          </router-link>
        </div>
        <div v-if="maxPages > 1" class="thread-pagination">
          <el-button :icon="ChevronLeft" :disabled="listPage <= 1" circle @click="listPage--" aria-label="上一页" />
          <span>{{ listPage }} / {{ maxPages }}</span>
          <el-button :icon="ChevronRight" :disabled="listPage >= maxPages" circle @click="listPage++" aria-label="下一页" />
        </div>
      </aside>

      <div v-loading="busy" class="chat-panel">
        <template v-if="selected">
          <header class="chat-header">
            <router-link to="/messages" class="mobile-back" aria-label="返回会话列表"><ArrowLeft :size="20" /></router-link>
            <el-avatar :size="42" :src="selected.peer_avatar_url || undefined" class="thread-avatar">
              {{ selected.peer_nickname?.slice(0, 1) || '?' }}
            </el-avatar>
            <div class="chat-person">
              <h2>{{ selected.peer_nickname }}</h2>
              <span class="chat-person__role">
                {{ peerRole(selected) }}
              </span>
            </div>
            <div class="connection-status">
              <span :class="['connection-dot', { online: messageStore.connection === 'online' }]"></span>
              {{ socketLabel }}
            </div>
          </header>
          <ConversationProductCard
            v-if="selected.subject_type === 'product'"
            :key="selected.product_id"
            :conversation="selected"
            :refresh-key="productRefreshKey"
          />
          <ConversationSubjectCard v-else :conversation="selected" />
          <div v-if="chatError" class="message-error">{{ chatError }}</div>
          <div ref="scrollPane" class="message-history" @scroll.passive="markVisibleRead">
            <div v-if="cursor" class="older-button">
              <el-button text :loading="olderBusy" @click="loadOlder">加载更早消息</el-button>
            </div>
            <div v-if="!messages.length" class="empty-chat-history">
              <MessageCircle :size="32" :stroke-width="1.2" />
              <p>发一条消息，开始沟通吧</p>
            </div>
            <div
              v-for="item in messages"
              :key="item.id"
              :class="['message-row', { own: String(item.sender_id) === ownId }]"
            >
              <div class="message-row__body">
                <MessageImage
                  v-if="item.message_type === 'image'"
                  :conversation-id="item.conversation_id"
                  :message-id="item.id"
                />
                <div v-else class="message-bubble">{{ item.content }}</div>
                <div class="message-meta">
                  <time>{{ formatTime(item.created_at) }}</time>
                  <span v-if="String(item.sender_id) === ownId">{{ item.read_at ? '已读' : '已发送' }}</span>
                </div>
              </div>
            </div>
          </div>
          <form class="message-composer" @submit.prevent="submitMessage">
            <p v-if="!selected.can_send" class="message-error">{{ selected.peer_is_active ? '相关信息已完结或不可用，仅可查看历史消息' : '对方账号暂不可用' }}</p>
            <textarea
              v-model="draft"
              maxlength="2000"
              :disabled="sending || imageSending || !selected.can_send"
              placeholder="输入消息…"
              aria-label="输入消息"
              @keydown.enter="handleComposerEnter"
            ></textarea>
            <div v-if="pendingImage" class="image-draft">
              <img :src="pendingPreview" alt="待发送图片" />
              <span>{{ pendingImage.name }}</span>
              <el-button text :disabled="imageSending" @click="clearImage">取消</el-button>
              <el-button type="primary" :loading="imageSending" :disabled="!canChooseImage" @click="submitImage">
                发送图片
              </el-button>
            </div>
            <div class="composer-actions">
              <input
                ref="fileInput"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                class="hidden-file"
                @change="chooseImage"
              />
              <span>Enter 发送 · Shift + Enter 换行</span>
              <el-button :icon="ImagePlus" :disabled="!canChooseImage" @click="fileInput?.click()">
                图片
              </el-button>
              <span class="composer-count">{{ draft.length }}/2000</span>
              <el-button type="primary" :icon="Send" :loading="sending" :disabled="!canSend" native-type="submit">发送</el-button>
            </div>
          </form>
        </template>
        <div v-else class="empty-chat">
          <router-link v-if="conversationId" to="/messages" class="mobile-back"><ArrowLeft :size="20" /> 返回会话列表</router-link>
          <MessageCircle :size="46" :stroke-width="1.2" />
          <h2>{{ chatError || '选择一条会话' }}</h2>
          <p v-if="!chatError">你的交易沟通记录会显示在这里。</p>
          <el-button v-if="chatError" @click="refreshAll">重试</el-button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.message-page { min-width: 0; }
.message-shell {
  margin-top: 20px;
  min-height: 550px;
  height: min(690px, 75vh);
  display: grid;
  grid-template-columns: minmax(240px, 32%) minmax(0, 1fr);
  overflow: hidden;
  border: 1px solid var(--ct-border);
  border-radius: var(--ct-radius-md);
  background: var(--ct-bg-surface);
}
.thread-list, .chat-panel { min-height: 0; display: flex; flex-direction: column; }
.thread-list { border-right: 1px solid var(--ct-border); }
.thread-list__head {
  display: flex; align-items: center; gap: 12px; padding: 20px;
  border-bottom: 1px solid var(--ct-border);
}
.thread-list__head h2, .chat-person h2 { color: var(--ct-text-primary); font-size: 17px; font-weight: 600; margin: 0; }
.thread-total { color: var(--ct-text-tertiary); font-size: 12px; }
.thread-list__body { flex: 1; min-height: 0; overflow-y: auto; }
.thread {
  border-bottom: 1px solid var(--ct-border);
  padding: 14px 16px; display: flex; gap: 12px; min-width: 0;
  color: var(--ct-text-primary); text-decoration: none;
}
.thread:hover, .thread.is-active { background: var(--ct-bg-subtle); }
.thread.is-active { box-shadow: inset 3px 0 var(--ct-accent); }
.thread-avatar { flex-shrink: 0; color: var(--ct-accent); background: var(--ct-bg-elevated); font-weight: 600; }
.thread__main { flex: 1; min-width: 0; }
.thread__top, .thread__bottom { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.thread__top strong, .thread__bottom > span:first-child, .thread__product {
  min-width: 0; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;
}
.thread__top time { flex-shrink: 0; color: var(--ct-text-tertiary); font-size: 11px; }
.thread__product { margin: 5px 0; font-size: 12px; color: var(--ct-accent); }
.thread__bottom { color: var(--ct-text-secondary); font-size: 13px; }
.unread-pill { flex-shrink: 0; background: var(--ct-accent); color: white; padding: 2px 6px; border-radius: 999px; font-size: 11px; }
.thread-pagination { display: flex; justify-content: center; align-items: center; gap: 10px; padding: 12px; border-top: 1px solid var(--ct-border); font-size: 12px; color: var(--ct-text-secondary); }
.chat-panel { min-width: 0; position: relative; }
.chat-header { display: flex; align-items: center; gap: 13px; padding: 16px 20px; border-bottom: 1px solid var(--ct-border); }
.chat-person { flex: 1; min-width: 0; }
.chat-person__role { display: block; color: var(--ct-text-tertiary); font-size: 12px; margin-top: 4px; }
.chat-person h2 { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.connection-status { display: flex; align-items: center; gap: 6px; flex-shrink: 0; font-size: 11px; color: var(--ct-text-tertiary); }
.connection-dot { height: 8px; width: 8px; border-radius: 50%; background: #b5aca0; }
.connection-dot.online { background: #42825c; }
.message-history { flex: 1; min-height: 0; overflow-y: auto; padding: 18px 20px; background: var(--ct-bg-canvas); }
.older-button { display: flex; justify-content: center; margin-bottom: 12px; }
.message-row { display: flex; justify-content: flex-start; margin: 12px 0; }
.message-row.own { justify-content: flex-end; }
.message-row__body { max-width: min(78%, 540px); min-width: 0; }
.message-bubble { border: 1px solid var(--ct-border); background: var(--ct-bg-surface); color: var(--ct-text-primary); border-radius: 4px 13px 13px 13px; padding: 11px 14px; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 14px; line-height: 1.65; }
.own .message-bubble { border-color: transparent; background: var(--ct-accent-soft); border-radius: 13px 4px 13px 13px; }
.message-meta { display: flex; gap: 9px; font-size: 11px; margin-top: 6px; color: var(--ct-text-tertiary); }
.own .message-meta { justify-content: flex-end; }
.message-composer { padding: 14px 18px; border-top: 1px solid var(--ct-border); background: var(--ct-bg-surface); }
.message-composer textarea { display: block; width: 100%; min-height: 76px; max-height: 150px; resize: vertical; border: 1px solid var(--ct-border); border-radius: var(--ct-radius-sm); padding: 10px; font: inherit; color: var(--ct-text-primary); background: var(--ct-bg-canvas); box-sizing: border-box; }
.message-composer textarea:focus { outline: 2px solid var(--ct-accent); outline-offset: 1px; }
.composer-actions { display: flex; gap: 12px; align-items: center; margin-top: 10px; color: var(--ct-text-tertiary); font-size: 11px; }
.hidden-file { display: none; }
.image-draft { display: flex; align-items: center; gap: 8px; margin-top: 8px; }
.image-draft img { width: 56px; height: 48px; object-fit: contain; border-radius: 6px; }
.image-draft > span { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; }
.composer-count { margin-left: auto; }
.empty-chat, .empty-thread, .empty-chat-history { color: var(--ct-text-tertiary); display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; text-align: center; padding: 30px 16px; }
.empty-chat { flex: 1; }
.empty-chat h2 { font-size: 19px; color: var(--ct-text-secondary); }
.empty-thread a { color: var(--ct-accent); font-size: 13px; }
.empty-chat-history { min-height: 160px; }
.message-error { padding: 10px 15px; color: #a34337; font-size: 13px; background: #fff4ef; overflow-wrap: anywhere; }
.mobile-back { display: none; }
@media (max-width: 760px) {
  .message-shell { grid-template-columns: minmax(0, 1fr); min-height: 480px; height: 75vh; }
  .message-shell:not(.has-selection) .chat-panel { display: none; }
  .message-shell.has-selection .thread-list { display: none; }
  .thread-list { border-right: 0; }
  .mobile-back { display: inline-flex; align-items: center; gap: 7px; color: var(--ct-accent); flex-shrink: 0; }
  .chat-header { padding: 12px; gap: 9px; }
  .chat-person h2 { font-size: 15px; }
  .connection-status { font-size: 10px; }
  .message-history { padding: 12px; }
  .message-composer { padding: 10px; }
  .composer-actions > span:not(.composer-count) { display: none; }
}
</style>
