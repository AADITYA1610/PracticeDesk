
import { useEffect, useMemo, useState } from 'react'
import {
  Bot,
  BookOpen,
  FileText,
  LoaderCircle,
  MessageCircle,
  Send,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import api, { getApiError } from '../services/api'

export default function AIAssistant({ firm, client, documents = [] }) {
  const [question, setQuestion] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [messages, setMessages] = useState([])
  const [asking, setAsking] = useState(false)
  const [error, setError] = useState('')
  const [pageLoading, setPageLoading] = useState(false)
  const [selectedEvidence, setSelectedEvidence] = useState(null)
  const [pageData, setPageData] = useState(null)

  const readyDocuments = useMemo(
    () => documents.filter((doc) =>
      doc.status === 'Ready' &&
      doc.extraction_status === 'Ready' &&
      doc.indexing_status === 'Ready'
    ),
    [documents]
  )

  useEffect(() => {
    setMessages([])
    setQuestion('')
    setDocumentId('')
    setError('')
    setSelectedEvidence(null)
    setPageData(null)
  }, [firm?.firm_id, client?.id])

  const askQuestion = async (event) => {
    event.preventDefault()

    const trimmedQuestion = question.trim()
    if (!trimmedQuestion || asking || !firm || !client) return

    setAsking(true)
    setError('')
    setSelectedEvidence(null)
    setPageData(null)

    const userMessage = {
      id: `${Date.now()}-user`,
      role: 'user',
      content: trimmedQuestion,
    }

    setMessages((current) => [...current, userMessage])
    setQuestion('')

    try {
      const response = await api.post(
        `/firms/${firm.firm_id}/clients/${client.id}/ask`,
        {
          question: trimmedQuestion,
          top_k: 5,
          document_id: documentId ? Number(documentId) : null,
        }
      )

      setMessages((current) => [
        ...current,
        {
          id: `${Date.now()}-assistant`,
          role: 'assistant',
          content: response.data.answer,
          status: response.data.status,
          answerMode: response.data.answer_mode,
          providerStatus: response.data.provider_status,
          citations: response.data.citations || [],
          evidence: response.data.evidence || [],
          cacheHit: response.data.cache_hit,
          potentialConflict: response.data.potential_conflict,
        },
      ])
    } catch (err) {
      setError(getApiError(err))
      setMessages((current) => current.filter(
        (message) => message.id !== userMessage.id
      ))
      setQuestion(trimmedQuestion)
    } finally {
      setAsking(false)
    }
  }

  const openCitation = async (citation) => {
    setSelectedEvidence(citation)
    setPageData(null)
    setPageLoading(true)
    setError('')

    try {
      const response = await api.get(citation.url)
      setPageData(response.data)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setPageLoading(false)
    }
  }

  if (!client) {
    return (
      <section id="ai-assistant" className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
        <Bot className="mx-auto text-slate-300" size={36} />
        <h2 className="mt-3 font-bold text-slate-800">Select a client workspace</h2>
        <p className="mt-1 text-sm text-slate-400">
          The assistant only searches documents belonging to the selected client.
        </p>
      </section>
    )
  }

  return (
    <section id="ai-assistant" className="space-y-6">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
          Document intelligence
        </p>
        <h2 className="mt-1 text-2xl font-bold text-slate-900">
          AI Assistant
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Ask questions about documents in {client.name}.
        </p>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.5fr_1fr]">
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-100 p-5">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-indigo-50 p-3 text-indigo-600">
                <Bot size={21} />
              </div>
              <div>
                <h3 className="font-bold text-slate-900">Ask your documents</h3>
                <p className="text-xs text-slate-400">
                  Answers are grounded in retrieved document evidence.
                </p>
              </div>
            </div>
            <span className="flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-700">
              <ShieldCheck size={14} /> Workspace scoped
            </span>
          </div>

          <div className="border-b border-slate-100 bg-slate-50/70 p-5">
            <label htmlFor="assistant-document" className="mb-2 block text-xs font-semibold text-slate-600">
              Search within
            </label>
            <select
              id="assistant-document"
              value={documentId}
              onChange={(event) => setDocumentId(event.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500"
            >
              <option value="">All Ready documents ({readyDocuments.length})</option>
              {readyDocuments.map((doc) => (
                <option key={doc.id} value={doc.id}>
                  {doc.filename}
                </option>
              ))}
            </select>
            <p className="mt-2 text-xs text-slate-400">
              Only fully processed and indexed documents are searchable.
            </p>
          </div>

          <div className="max-h-[520px] min-h-[300px] space-y-5 overflow-y-auto p-5">
            {messages.length === 0 ? (
              <div className="flex min-h-[270px] flex-col items-center justify-center text-center">
                <div className="rounded-2xl bg-indigo-50 p-4 text-indigo-600">
                  <Sparkles size={28} />
                </div>
                <h3 className="mt-4 font-bold text-slate-800">
                  What would you like to know?
                </h3>
                <p className="mt-2 max-w-sm text-sm leading-6 text-slate-400">
                  Ask about invoice totals, payment terms, vendors, agreement clauses,
                  or any information contained in your documents.
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-2">
                  {[
                    'What is the invoice total?',
                    'What are the payment terms?',
                    'Who is the supplier?',
                  ].map((suggestion) => (
                    <button
                      key={suggestion}
                      onClick={() => setQuestion(suggestion)}
                      className="rounded-full border border-slate-200 px-3 py-2 text-xs text-slate-600 transition hover:border-indigo-300 hover:bg-indigo-50"
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  <div className={`max-w-[95%] rounded-2xl p-4 ${
                    message.role === 'user'
                      ? 'bg-indigo-600 text-white'
                      : 'border border-slate-200 bg-slate-50 text-slate-800'
                  }`}>
                    <div className="mb-2 flex items-center gap-2 text-xs font-semibold opacity-80">
                      {message.role === 'user' ? (
                        'You'
                      ) : (
                        <>
                          <Bot size={15} /> Practice Desk Assistant
                        </>
                      )}
                    </div>

                    <p className="whitespace-pre-wrap text-sm leading-7">
                      {message.content}
                    </p>

                    {message.role === 'assistant' && (
                      <>
                        <div className="mt-3 flex flex-wrap gap-2">
                          <span className={`rounded-full px-2.5 py-1 text-[10px] font-semibold ${
                            message.status === 'answered'
                              ? 'bg-emerald-100 text-emerald-700'
                              : 'bg-amber-100 text-amber-700'
                          }`}>
                            {message.status === 'answered' ? 'Evidence found' : 'Insufficient evidence'}
                          </span>

                          {message.cacheHit && (
                            <span className="rounded-full bg-violet-100 px-2.5 py-1 text-[10px] font-semibold text-violet-700">
                              Cached response
                            </span>
                          )}

                          {message.answerMode === 'extractive' && (
                            <span className="rounded-full bg-slate-200 px-2.5 py-1 text-[10px] font-semibold text-slate-600">
                              Extractive answer
                            </span>
                          )}
                        </div>

                        {message.potentialConflict && (
                          <p className="mt-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
                            Potential conflict detected between document evidence.
                          </p>
                        )}

                        {message.status === 'answered' && message.citations.length > 0 && (
                          <div className="mt-4 border-t border-slate-200 pt-3">
                            <p className="mb-2 text-xs font-bold text-slate-600">
                              Supporting source citations
                            </p>
                            <div className="space-y-2">
                              {message.citations.map((citation, index) => (
                                <button
                                  key={`${citation.document_id}-${citation.page_number}-${index}`}
                                  onClick={() => openCitation(citation)}
                                  className="flex w-full items-start gap-2 rounded-lg border border-slate-200 bg-white p-3 text-left transition hover:border-indigo-300 hover:bg-indigo-50"
                                >
                                  <FileText className="mt-0.5 shrink-0 text-indigo-600" size={16} />
                                  <span className="min-w-0">
                                    <span className="block truncate text-xs font-semibold text-slate-800">
                                      {citation.filename}
                                    </span>
                                    <span className="mt-1 block text-xs text-indigo-600">
                                      Open page {citation.page_number}
                                    </span>
                                  </span>
                                </button>
                              ))}
                            </div>
                          </div>
                        )}

                        {message.status === 'insufficient_evidence' && message.evidence.length > 0 && (
                          <div className="mt-4 border-t border-slate-200 pt-3">
                            <p className="mb-1 text-xs font-bold text-amber-800">
                              Retrieved context — not supporting evidence
                            </p>
                            <p className="mb-2 text-xs leading-5 text-slate-500">
                              These pages were retrieved during the search, but they did not establish an answer to your question.
                            </p>
                            <div className="space-y-2">
                              {message.evidence.map((item, index) => (
                                <button
                                  key={`${item.document_id}-${item.page_number}-${index}`}
                                  onClick={() => openCitation({ ...item, url: item.url })}
                                  className="flex w-full items-start gap-2 rounded-lg border border-amber-100 bg-white p-3 text-left transition hover:border-amber-300 hover:bg-amber-50"
                                >
                                  <FileText className="mt-0.5 shrink-0 text-amber-600" size={16} />
                                  <span className="min-w-0">
                                    <span className="block truncate text-xs font-semibold text-slate-800">
                                      {item.filename}
                                    </span>
                                    <span className="mt-1 block text-xs text-amber-700">
                                      Inspect retrieved page {item.page_number}
                                    </span>
                                  </span>
                                </button>
                              ))}
                            </div>
                          </div>
                        )}
                      </>
                    )}
                  </div>
                </div>
              ))
            )}

            {asking && (
              <div className="flex items-center gap-3 text-sm text-slate-500">
                <LoaderCircle className="animate-spin text-indigo-600" size={18} />
                Searching workspace evidence...
              </div>
            )}
          </div>

          {error && (
            <div role="alert" className="mx-5 mb-3 whitespace-pre-wrap rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}

          <form onSubmit={askQuestion} className="border-t border-slate-100 p-4">
            <div className="flex items-end gap-3">
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form.requestSubmit()
                  }
                }}
                rows={2}
                maxLength={2000}
                placeholder={readyDocuments.length ? 'Ask a question about your documents...' : 'Upload and index a document to start asking questions.'}
                disabled={asking || readyDocuments.length === 0}
                className="min-h-[54px] flex-1 resize-y rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-indigo-500 disabled:bg-slate-50"
              />
              <button
                type="submit"
                disabled={asking || !question.trim() || readyDocuments.length === 0}
                className="flex h-[54px] items-center gap-2 rounded-xl bg-indigo-600 px-5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {asking ? <LoaderCircle className="animate-spin" size={17} /> : <Send size={17} />}
                <span className="hidden sm:inline">Ask</span>
              </button>
            </div>
            <p className="mt-2 text-[11px] text-slate-400">
              Enter to ask · Shift + Enter for a new line
            </p>
          </form>
        </div>

        <div className="space-y-5">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center gap-3">
              <div className="rounded-xl bg-emerald-50 p-3 text-emerald-600">
                <BookOpen size={20} />
              </div>
              <div>
                <h3 className="font-bold text-slate-900">Searchable documents</h3>
                <p className="text-xs text-slate-400">Current client workspace</p>
              </div>
            </div>
            <p className="mt-4 text-3xl font-bold text-slate-900">
              {readyDocuments.length}
            </p>
            <p className="mt-1 text-xs text-slate-400">
              Ready and indexed documents
            </p>
          </div>

          <div className="rounded-2xl border border-indigo-100 bg-indigo-50/70 p-5">
            <h3 className="font-bold text-indigo-900">How answers work</h3>
            <ul className="mt-3 space-y-3 text-sm leading-6 text-indigo-800">
              <li>• Searches only the selected client's indexed documents.</li>
              <li>• Shows supporting passages and document page citations.</li>
              <li>• Abstains when available evidence is insufficient.</li>
              <li>• Reuses eligible cached responses while evidence remains unchanged.</li>
            </ul>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-slate-900">Source page viewer</h3>
              {selectedEvidence && (
                <button
                  onClick={() => {
                    setSelectedEvidence(null)
                    setPageData(null)
                  }}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
                  aria-label="Close source viewer"
                >
                  <X size={17} />
                </button>
              )}
            </div>

            {!selectedEvidence ? (
              <div className="py-8 text-center">
                <MessageCircle className="mx-auto text-slate-300" size={28} />
                <p className="mt-3 text-sm text-slate-400">
                  Select a source page to inspect its contents.
                </p>
              </div>
            ) : (
              <div className="mt-4">
                <p className="text-xs font-semibold text-slate-700">
                  {selectedEvidence.filename}
                </p>
                <p className="mt-1 text-xs text-indigo-600">
                  Page {selectedEvidence.page_number}
                </p>

                {pageLoading ? (
                  <div className="flex items-center gap-2 py-8 text-sm text-slate-400">
                    <LoaderCircle size={17} className="animate-spin" />
                    Loading source page...
                  </div>
                ) : pageData ? (
                  <div className="mt-3 max-h-[420px] overflow-y-auto rounded-xl bg-slate-50 p-4">
                    {pageData.warnings && (
                      <p className="mb-3 rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
                        {pageData.warnings}
                      </p>
                    )}
                    <p className="whitespace-pre-wrap break-words text-xs leading-6 text-slate-700">
                      {pageData.extracted_text || 'No transcription available.'}
                    </p>
                  </div>
                ) : null}
              </div>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
