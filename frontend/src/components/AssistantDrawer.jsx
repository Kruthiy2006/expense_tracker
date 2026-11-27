import { ArrowUpRight, CircleAlert, Info, RotateCcw, SendHorizontal, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { SUGGESTED_QUESTIONS, sendAssistantMessage } from '../services/assistant'
import { expenseErrorMessage } from '../services/expenses'
import { formatINR } from '../utils/format'
import Button from './ui/Button'
import Drawer from './ui/Drawer'

const INTENT_LABELS = {
  spending_summary: 'Spending summary',
  category_spending: 'Category spending',
  income_and_cash: 'Income & cash',
  overspending_analysis: 'Overspending',
  remaining_budget: 'Budget balance',
  food_delivery_spending: 'Food delivery',
  upcoming_groceries: 'Upcoming groceries',
  smart_cart_comparison: 'Smart cart quotes',
  affordability_check: 'Affordability scenario',
  unsupported: 'Guidance',
}

const METRIC_TONES = {
  neutral: 'border-line bg-canvas text-ink',
  positive: 'border-emerald-200 bg-brand-soft text-brand-strong',
  warning: 'border-amber-200 bg-amber-50 text-amber-950',
  negative: 'border-red-200 bg-red-50 text-red-800',
}

function linkTarget(link) {
  const query = new URLSearchParams(link.query ?? {}).toString()
  return query ? `${link.path}?${query}` : link.path
}

function metricDisplay(metric) {
  if (metric.kind === 'currency' && metric.amount !== null && metric.amount !== undefined) {
    return formatINR(Number(metric.amount))
  }
  return metric.value
}

function SummaryCards({ metrics }) {
  if (!metrics?.length) return null
  return (
    <dl className="mt-3 grid grid-cols-2 gap-2">
      {metrics.map((metric) => (
        <div
          key={metric.key}
          className={`min-w-0 rounded-control border px-2.5 py-2 ${METRIC_TONES[metric.tone] ?? METRIC_TONES.neutral}`}
        >
          <dt className="truncate text-[0.7rem] font-medium opacity-80">{metric.label}</dt>
          <dd className="mt-0.5 text-sm font-semibold tabular-nums [overflow-wrap:anywhere]">
            {metricDisplay(metric)}
          </dd>
        </div>
      ))}
    </dl>
  )
}

function AssistantBubble({ turn, busy, onSelectQuestion, onNavigate }) {
  const { response } = turn
  return (
    <article className="max-w-[95%] rounded-panel border border-line bg-surface p-3.5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1.5 font-semibold text-accent">
          <Sparkles aria-hidden="true" className="size-3.5" />
          {INTENT_LABELS[response.intent] ?? 'FinPulse AI'}
        </span>
        {response.period?.label && (
          <span className="rounded-control bg-canvas px-2 py-0.5 font-medium text-muted">
            {response.period.label}
          </span>
        )}
      </div>

      <p className="mt-2 text-sm leading-relaxed text-ink [overflow-wrap:anywhere]">{response.answer}</p>

      <SummaryCards metrics={response.metrics} />

      {response.assumptions?.length > 0 && (
        <details className="mt-3 rounded-control border border-line bg-canvas px-2.5 text-xs">
          <summary className="cursor-pointer py-1.5 font-medium text-muted">Assumptions &amp; scope</summary>
          <ul className="list-disc space-y-1 pb-2.5 pl-4 text-muted">
            {response.assumptions.map((item, index) => <li key={index}>{item}</li>)}
          </ul>
        </details>
      )}

      {response.links?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {response.links.map((link) => (
            <Link
              key={`${link.path}-${link.label}`}
              to={linkTarget(link)}
              onClick={onNavigate}
              className="inline-flex items-center gap-1 rounded-control border border-line bg-canvas px-2.5 py-1 text-xs font-medium text-ink transition hover:border-brand hover:text-brand-strong"
            >
              {link.label}
              <ArrowUpRight aria-hidden="true" className="size-3.5" />
            </Link>
          ))}
        </div>
      )}

      {response.suggested_questions?.length > 0 && (
        <div className="mt-3 border-t border-line pt-2.5">
          <p className="mb-1.5 text-xs font-medium text-muted">Try asking:</p>
          <div className="flex flex-wrap gap-1.5">
            {response.suggested_questions.map((question) => (
              <button
                key={question}
                type="button"
                disabled={busy}
                onClick={() => onSelectQuestion(question)}
                className="rounded-control border border-line bg-surface px-2.5 py-1 text-left text-xs font-medium text-ink transition hover:border-accent hover:bg-accent-soft hover:text-accent disabled:opacity-50"
              >
                {question}
              </button>
            ))}
          </div>
        </div>
      )}
    </article>
  )
}

export default function AssistantDrawer({ open, onClose }) {
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [failedPrompt, setFailedPrompt] = useState(null)
  const abortRef = useRef(null)
  const endRef = useRef(null)
  const inputRef = useRef(null)
  const nextId = useRef(1)

  useEffect(() => {
    if (open) {
      endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
    }
  }, [open, messages, busy, error])

  useEffect(() => () => abortRef.current?.abort(), [])

  async function submit(rawText, { appendUser = true } = {}) {
    const text = rawText.trim()
    if (!text || busy) return

    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    const history = messages.slice(-10).map((turn) => ({
      role: turn.role,
      content: turn.role === 'user' ? turn.text : turn.response.answer,
    }))

    if (appendUser) {
      setMessages((previous) => [...previous, { id: nextId.current++, role: 'user', text }])
      setInput('')
    }
    setBusy(true)
    setError(null)
    setFailedPrompt(null)

    try {
      const response = await sendAssistantMessage(text, history, controller.signal)
      setMessages((previous) => [...previous, { id: nextId.current++, role: 'assistant', response }])
    } catch (requestError) {
      if (controller.signal.aborted) return
      setError(requestError)
      setFailedPrompt(text)
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null
        setBusy(false)
      }
    }
  }

  function handleFormSubmit(event) {
    event.preventDefault()
    submit(input)
  }

  function clearConversation() {
    abortRef.current?.abort()
    abortRef.current = null
    setMessages([])
    setError(null)
    setFailedPrompt(null)
    setBusy(false)
    inputRef.current?.focus()
  }

  return (
    <Drawer
      id="assistant-drawer"
      title="Ask FinPulse AI"
      open={open}
      onClose={onClose}
      className="max-w-[30rem]"
      contentClassName="h-full overflow-hidden"
      bodyClassName="min-h-0 flex-1 overflow-hidden p-0"
    >
      <div className="flex items-center justify-between gap-2 border-b border-line bg-canvas px-4 py-2.5 sm:px-5">
        <p className="flex min-w-0 items-center gap-1.5 text-xs text-muted">
          <Info aria-hidden="true" className="size-3.5 shrink-0 text-accent" />
          <span className="truncate">Rule-based assistant · Synthetic demo data (read-only)</span>
        </p>
        <Button
          variant="ghost"
          size="compact"
          disabled={messages.length === 0 && !error}
          onClick={clearConversation}
          aria-label="Clear conversation"
          className="shrink-0 text-xs"
        >
          <RotateCcw aria-hidden="true" className="size-3.5" />
          Clear
        </Button>
      </div>

      <div
        role="log"
        aria-live="polite"
        aria-label="Conversation history"
        className="flex-1 space-y-3 overflow-y-auto bg-canvas/50 px-4 py-4 sm:px-5"
      >
        {messages.length === 0 ? (
          <div className="space-y-4">
            <div className="rounded-panel border border-indigo-100 bg-accent-soft p-4">
              <div className="flex items-center gap-2 font-semibold text-accent">
                <Sparkles aria-hidden="true" className="size-4" />
                <span>Rule-based financial assistant</span>
              </div>
              <p className="mt-1.5 text-sm leading-relaxed text-ink">
                Ask about your spending, category budgets, food delivery totals, upcoming groceries, smart-cart quotes, or hypothetical affordability scenarios.
              </p>
              <p className="mt-2 text-xs leading-relaxed text-muted">
                Powered by deterministic calculations on your synthetic demo ledger — no external API keys, and read-only (will not modify budgets or place orders).
              </p>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-semibold tracking-wide text-muted uppercase">Suggested questions</p>
              <div className="grid gap-2">
                {SUGGESTED_QUESTIONS.map((question) => (
                  <button
                    key={question}
                    type="button"
                    disabled={busy}
                    onClick={() => submit(question)}
                    className="rounded-control border border-line bg-surface px-3 py-2.5 text-left text-sm font-medium text-ink transition hover:border-accent hover:bg-accent-soft hover:text-accent disabled:opacity-50"
                  >
                    {question}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          messages.map((turn) => (
            turn.role === 'user' ? (
              <div key={turn.id} className="flex justify-end">
                <div className="max-w-[85%] rounded-panel bg-brand px-3.5 py-2.5 text-sm text-white shadow-sm [overflow-wrap:anywhere]">
                  <span className="sr-only">You asked: </span>
                  {turn.text}
                </div>
              </div>
            ) : (
              <AssistantBubble
                key={turn.id}
                turn={turn}
                busy={busy}
                onSelectQuestion={(question) => submit(question)}
                onNavigate={onClose}
              />
            )
          ))
        )}

        {busy && (
          <div role="status" className="inline-flex items-center gap-2 rounded-panel border border-line bg-surface px-3.5 py-2.5 text-sm text-muted">
            <span className="size-2 animate-pulse rounded-full bg-accent" aria-hidden="true" />
            Calculating from your demo ledger…
          </div>
        )}

        {error && (
          <div role="alert" className="rounded-panel border border-red-200 bg-red-50 p-3.5 text-sm text-red-800">
            <div className="flex items-start gap-2">
              <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <div className="min-w-0 flex-1">
                <p className="font-semibold">Could not get an answer</p>
                <p className="mt-0.5 text-xs leading-relaxed">{expenseErrorMessage(error)}</p>
                {failedPrompt && (
                  <Button
                    variant="secondary"
                    size="compact"
                    className="mt-2"
                    onClick={() => submit(failedPrompt, { appendUser: false })}
                  >
                    Retry question
                  </Button>
                )}
              </div>
            </div>
          </div>
        )}

        <div ref={endRef} />
      </div>

      <form onSubmit={handleFormSubmit} className="border-t border-line bg-surface p-3 sm:p-4">
        <div className="flex items-center gap-2">
          <label htmlFor="assistant-message-input" className="sr-only">Ask a financial question</label>
          <input
            ref={inputRef}
            id="assistant-message-input"
            type="text"
            value={input}
            maxLength={1000}
            disabled={busy}
            placeholder="Ask about spending, budgets, or affordability…"
            onChange={(event) => setInput(event.target.value)}
            className="control flex-1"
          />
          <Button type="submit" size="icon" disabled={busy || !input.trim()} aria-label="Send question">
            <SendHorizontal aria-hidden="true" className="size-4" />
          </Button>
        </div>
      </form>
    </Drawer>
  )
}
