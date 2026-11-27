// 全局状态：会话流 / 右栏上下文 / 设置
import { create } from 'zustand'
import { api, streamChat } from '../api/client'
import type { Card, ChatMessage } from '../api/types'

interface AppState {
  // 会话
  conversationId: number | null
  conversations: any[]
  messages: ChatMessage[]
  generating: boolean
  abort?: AbortController

  // 右栏
  context: any
  featureStatus: any

  // 弹窗
  settingsOpen: boolean
  profileOpen: boolean
  scheduleOpen: boolean

  // actions
  refreshConversations: () => Promise<void>
  refreshContext: () => Promise<void>
  refreshFeatureStatus: () => Promise<void>
  loadConversation: (id: number) => Promise<void>
  deleteConversation: (id: number) => Promise<void>
  newConversation: () => void
  send: (text: string) => Promise<void>
  regenerate: () => Promise<void>
  stop: () => void
  setSettingsOpen: (open: boolean) => void
  setProfileOpen: (open: boolean) => void
  setScheduleOpen: (open: boolean) => void
}

let msgSeq = 0
const nextId = () => `m${++msgSeq}`

export const useApp = create<AppState>((set, get) => ({
  conversationId: null,
  conversations: [],
  messages: [],
  generating: false,
  context: null,
  featureStatus: null,
  settingsOpen: false,
  profileOpen: false,
  scheduleOpen: false,

  refreshConversations: async () =>
    set({ conversations: await api.conversations() }),

  refreshContext: async () => set({ context: await api.context() }),

  refreshFeatureStatus: async () => set({ featureStatus: await api.featureStatus() }),

  loadConversation: async (id) => {
    const data = await api.conversation(id)
    set({
      conversationId: id,
      messages: data.messages.map((m: any) => ({
        id: nextId(), role: m.role, content: m.content, cards: m.cards || [],
      })),
    })
  },

  deleteConversation: async (id) => {
    await api.deleteConversation(id)
    set({
      conversations: get().conversations.filter((c) => c.id !== id),
      ...(get().conversationId === id ? { conversationId: null, messages: [] } : {}),
    })
  },

  newConversation: () => set({ conversationId: null, messages: [] }),

  send: async (text) => {
    if (!text.trim() || get().generating) return
    const userMsg: ChatMessage = { id: nextId(), role: 'user', content: text, cards: [] }
    const aiMsg: ChatMessage = { id: nextId(), role: 'assistant', content: '', cards: [], streaming: true, toolStatuses: [] }
    set({ messages: [...get().messages, userMsg, aiMsg], generating: true })
    const ctrl = new AbortController()
    set({ abort: ctrl })

    const patchAI = (fn: (m: ChatMessage) => ChatMessage) =>
      set({
        messages: get().messages.map((m) => (m.id === aiMsg.id ? fn(m) : m)),
      })

    try {
      await streamChat(
        { conversation_id: get().conversationId, content: text },
        {
          signal: ctrl.signal,
          onEvent: (ev) => {
            switch (ev.event) {
              case 'meta':
                if (ev.conversation_id) set({ conversationId: ev.conversation_id })
                break
              case 'delta':
                patchAI((m) => ({ ...m, content: m.content + ev.text }))
                break
              case 'tool_status':
                patchAI((m) => ({
                  ...m,
                  toolStatuses: [...(m.toolStatuses || []).filter((t) => t.name !== ev.name),
                                 { name: ev.name, status: ev.status }],
                }))
                break
              case 'card':
                patchAI((m) => ({ ...m, cards: [...m.cards, ev.card as Card] }))
                break
              case 'error':
                patchAI((m) => ({ ...m, error: ev.message }))
                break
              case 'done':
                patchAI((m) => ({ ...m, streaming: false }))
                break
            }
          },
        },
      )
    } catch (e: any) {
      if (e.name !== 'AbortError') {
        patchAI((m) => ({ ...m, error: `网络异常：${e.message}`, streaming: false }))
      }
    } finally {
      patchAI((m) => ({ ...m, streaming: false }))
      set({ generating: false, abort: undefined })
      get().refreshConversations()
    }
  },

  stop: () => {
    get().abort?.abort()
    set({ generating: false })
  },

  regenerate: async () => {
    if (get().generating) return
    const msgs = get().messages
    const idx = msgs.map((m) => m.role).lastIndexOf('user')
    if (idx < 0) return
    const text = msgs[idx].content
    set({ messages: msgs.slice(0, idx) })
    await get().send(text)
  },

  setSettingsOpen: (open) => set({ settingsOpen: open }),
  setProfileOpen: (open) => set({ profileOpen: open }),
  setScheduleOpen: (open) => set({ scheduleOpen: open }),
}))
