import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  AlertCircleIcon,
  ClipboardPlusIcon,
  Loader2Icon,
  MessageCircleIcon,
  RotateCcwIcon,
  SendIcon,
  ShieldAlertIcon,
  SparklesIcon,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'
import { useChat, useClearChat, useSendChatMessage, type ChatMessage } from '@/lib/chat'
import { cn } from '@/lib/utils'

const EXAMPLES = ['My AC is not cooling', 'AC la thanni leak aagudhu', "What's the status of my request?"]

/** The customer help chatbot (app.ml.chat): a button in the corner that opens the conversation. */
export function ChatWidget({ shopName }: { shopName: string }) {
  const [open, setOpen] = useState(false)

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button size="lg" className="fixed right-4 bottom-4 z-40 rounded-full shadow-lg sm:right-6 sm:bottom-6">
          <MessageCircleIcon aria-hidden="true" />
          Ask for help
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="w-full gap-0 p-0 sm:max-w-md">
        <ChatPanel shopName={shopName} open={open} onRaise={() => setOpen(false)} />
      </SheetContent>
    </Sheet>
  )
}

function ChatPanel({ shopName, open, onRaise }: { shopName: string; open: boolean; onRaise: () => void }) {
  const chat = useChat(open)
  const send = useSendChatMessage()
  const clear = useClearChat()
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<string | null>(null)
  const bottom = useRef<HTMLDivElement>(null)

  const messages = chat.data ?? []

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' })
  }, [messages.length, pending])

  function submit(text: string) {
    const message = text.trim()
    if (!message || send.isPending) return
    setPending(message)
    setDraft('')
    send.mutate(message, {
      onSettled: () => setPending(null),
      // Put it back, so a failed message doesn't have to be typed again.
      onError: () => setDraft(message),
    })
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault()
    submit(draft)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit(draft)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <SheetHeader className="border-b pr-12">
        <SheetTitle>Help from {shopName}</SheetTitle>
        <SheetDescription>Ask about a problem with your appliance, or about your requests. English or Tamil.</SheetDescription>
      </SheetHeader>

      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {chat.isPending ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2Icon className="size-4 animate-spin" aria-hidden="true" /> Loading…
          </p>
        ) : chat.isError ? (
          <p className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircleIcon className="size-4" aria-hidden="true" /> Couldn't load the conversation: {chat.error.message}
          </p>
        ) : (
          messages.length === 0 &&
          !pending && (
            <div className="space-y-3">
              <p className="text-sm text-muted-foreground">Hi! What can I help you with? For example:</p>
              <div className="flex flex-wrap gap-2">
                {EXAMPLES.map((example) => (
                  <Button key={example} variant="outline" size="sm" onClick={() => submit(example)}>
                    {example}
                  </Button>
                ))}
              </div>
            </div>
          )
        )}

        {messages.map((message) => (
          <Bubble key={message.id} message={message} onRaise={onRaise} />
        ))}

        {pending && (
          <>
            <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm whitespace-pre-wrap text-primary-foreground">
              {pending}
            </div>
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2Icon className="size-4 animate-spin" aria-hidden="true" /> Thinking…
            </p>
          </>
        )}
        {send.isError && (
          <p className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircleIcon className="size-4" aria-hidden="true" /> {send.error.message}
          </p>
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={handleSubmit} className="space-y-2 border-t p-3">
        <div className="flex items-end gap-2">
          <Textarea
            aria-label="Your message"
            rows={2}
            maxLength={1000}
            className="min-h-0 resize-none"
            placeholder="Type your question…"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
          />
          <Button type="submit" size="icon" disabled={!draft.trim() || send.isPending} aria-label="Send">
            <SendIcon aria-hidden="true" />
          </Button>
        </div>
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs text-muted-foreground">Answers are written by AI and may be wrong.</p>
          {messages.length > 0 && (
            <Button type="button" variant="ghost" size="sm" disabled={clear.isPending} onClick={() => clear.mutate()}>
              <RotateCcwIcon aria-hidden="true" />
              New chat
            </Button>
          )}
        </div>
      </form>
    </div>
  )
}

function Bubble({ message, onRaise }: { message: ChatMessage; onRaise: () => void }) {
  const navigate = useNavigate()

  if (message.sender === 'customer') {
    return (
      <div className="ml-auto max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-sm whitespace-pre-wrap text-primary-foreground">
        {message.text}
      </div>
    )
  }

  const safety = message.source === 'safety_rule'
  return (
    <div
      className={cn(
        'max-w-[90%] rounded-2xl rounded-bl-sm border px-3 py-2 text-sm',
        safety ? 'border-destructive/40 bg-destructive/5' : 'bg-muted/40',
      )}
    >
      {safety && (
        <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-destructive">
          <ShieldAlertIcon className="size-3.5" aria-hidden="true" /> Safety first
        </p>
      )}
      <p className="whitespace-pre-wrap">{message.text}</p>
      {message.source === 'ai' && (
        <p className="mt-1.5 flex items-center gap-1 text-xs text-muted-foreground">
          <SparklesIcon className="size-3" aria-hidden="true" /> AI
        </p>
      )}
      {message.suggested_complaint && (
        <Button
          variant={safety ? 'destructive' : 'outline'}
          size="sm"
          className="mt-2"
          onClick={() => {
            onRaise()
            navigate('/portal/requests/new', { state: { description: message.suggested_complaint } })
          }}
        >
          <ClipboardPlusIcon aria-hidden="true" />
          Raise a request
        </Button>
      )}
    </div>
  )
}
