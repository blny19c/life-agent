// 前后端契约类型：与 app/core/cards/schemas/*.json 一一对应
export interface Card {
  type: 'weather' | 'outfit' | 'recipe' | 'restaurant' | 'itinerary' | 'mall' | 'attraction'
  schema_version: string
  data_source: 'mock' | 'real' | 'degraded'
  generated_at: string
  payload: Record<string, any>
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  cards: Card[]
  toolStatuses?: { name: string; status: string }[]
  streaming?: boolean
  error?: string
}
