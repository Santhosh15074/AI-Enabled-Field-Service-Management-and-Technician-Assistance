import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'

export type ChatMessage = {
  id: number
  sender: 'customer' | 'assistant'
  text: string
  // What wrote an assistant reply (app.ml.chat): Gemini, the safety rule, or plain rules when Gemini was unavailable.
  source: 'ai' | 'safety_rule' | 'rules' | null
  // Set when the reply offers to raise a request: the complaint to prefill the form with.
  suggested_complaint: string | null
  created_at: string
}

const CHAT = ['chat']

export function useChat(enabled: boolean) {
  return useQuery({ queryKey: CHAT, queryFn: () => api<ChatMessage[]>('/api/chat'), enabled })
}

export function useSendChatMessage() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (message: string) => api<ChatMessage[]>('/api/chat', { method: 'POST', body: { message } }),
    // The reply arrives with the saved copy of the customer's own message, so both are appended at once.
    onSuccess: (sent) => queryClient.setQueryData<ChatMessage[]>(CHAT, (old) => [...(old ?? []), ...sent]),
  })
}

export function useClearChat() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/api/chat', { method: 'DELETE' }),
    onSuccess: () => queryClient.setQueryData<ChatMessage[]>(CHAT, []),
  })
}
