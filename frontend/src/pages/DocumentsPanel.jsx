
import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  FileImage,
  FileText,
  LoaderCircle,
  RefreshCw,
  Upload,
  X,
  ReceiptText,
} from 'lucide-react'
import api, { getApiError } from '../services/api'
import InvoiceDetails from '../components/InvoiceDetails'

function Status({ value }) {
  const styles = {
    Ready: 'bg-emerald-50 text-emerald-700',
    Queued: 'bg-amber-50 text-amber-700',
    Processing: 'bg-blue-50 text-blue-700',
    Failed: 'bg-red-50 text-red-700',
    Pending: 'bg-slate-100 text-slate-600',
  }

  return (
    <span className={`rounded-full px-3 py-1 text-xs font-semibold ${styles[value] || 'bg-slate-100 text-slate-600'}`}>
      {value || 'Unknown'}
    </span>
  )
}

function formatSize(bytes) {
  if (!bytes) return '0 KB'
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatDate(value) {
  if (!value) return '—'
  return new Date(value).toLocaleString('en-IN', {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

export default function DocumentsPanel({ firm, client }) {
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [selectedFiles, setSelectedFiles] = useState([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [pageDocument, setPageDocument] = useState(null)
  const [pageNumber, setPageNumber] = useState(1)
  const [pageData, setPageData] = useState(null)
  const [pageLoading, setPageLoading] = useState(false)
  const [invoiceDocument, setInvoiceDocument] = useState(null)

  const loadDocuments = useCallback(async (showLoader = false) => {
    if (!firm?.firm_id || !client?.id) {
      setDocuments([])
      return false
    }

    if (showLoader) setLoading(true)

    try {
      const response = await api.get(
        `/firms/${firm.firm_id}/clients/${client.id}/documents`
      )
      setDocuments(response.data)
      return true
    } catch (err) {
      setError(getApiError(err))
      return false
    } finally {
      if (showLoader) setLoading(false)
    }
  }, [firm?.firm_id, client?.id])

  useEffect(() => {
    setDocuments([])
    setSelectedFiles([])
    setPageDocument(null)
    setPageData(null)
    setInvoiceDocument(null)
    setError('')
    setNotice('')

    if (firm && client) loadDocuments(true)
  }, [firm?.firm_id, client?.id, loadDocuments])

  useEffect(() => {
    if (!firm || !client) return undefined

    const timer = window.setInterval(() => {
      loadDocuments(false)
    }, 5000)

    return () => window.clearInterval(timer)
  }, [firm, client, loadDocuments])

  const handleFileSelection = (event) => {
    const files = Array.from(event.target.files || [])

    setSelectedFiles((current) => {
      const existing = new Set(
        current.map((file) => `${file.name}-${file.size}-${file.lastModified}`)
      )

      return [
        ...current,
        ...files.filter(
          (file) => !existing.has(`${file.name}-${file.size}-${file.lastModified}`)
        ),
      ]
    })

    setError('')
    setNotice('')
    event.target.value = ''
  }

  const uploadFiles = async () => {
    if (!firm || !client || selectedFiles.length === 0 || uploading) return

    setUploading(true)
    setError('')
    setNotice('')

    const filesToUpload = [...selectedFiles]
    const failedFiles = []
    const failures = []
    let uploaded = 0
    let duplicates = 0

    try {
      for (const file of filesToUpload) {
        const formData = new FormData()
        formData.append('file', file)

        try {
          const response = await api.post(
            `/firms/${firm.firm_id}/clients/${client.id}/documents`,
            formData
          )

          if (response.data.duplicate) duplicates += 1
          else uploaded += 1
        } catch (err) {
          failedFiles.push(file)
          failures.push(`${file.name}: ${getApiError(err)}`)
        }
      }

      setSelectedFiles(failedFiles)

      const summary = []
      if (uploaded) summary.push(`${uploaded} uploaded and queued`)
      if (duplicates) summary.push(`${duplicates} duplicate(s) skipped`)

      if (summary.length) setNotice(summary.join(' · '))

      if (failures.length) {
        setError(`Some files could not be uploaded. Failed files remain selected:\n\n${failures.join('\n')}`)
      }

      const refreshed = await loadDocuments(true)

      if (!refreshed && !failures.length) {
        setError('Upload completed, but the document list could not be refreshed.')
      }
    } finally {
      setUploading(false)
    }
  }

  const openPage = async (document, page = 1) => {
    setPageDocument(document)
    setPageNumber(page)
    setPageData(null)
    setPageLoading(true)
    setError('')

    try {
      const response = await api.get(
        `/firms/${firm.firm_id}/clients/${client.id}/documents/${document.id}/pages/${page}`
      )
      setPageData(response.data)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setPageLoading(false)
    }
  }

  const openSelectedPage = async () => {
    if (!pageDocument || pageNumber < 1) return
    await openPage(pageDocument, pageNumber)
  }

  if (!client) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-8 text-center">
        <FileText className="mx-auto text-slate-300" size={34} />
        <h3 className="mt-3 font-bold text-slate-800">Select a client workspace</h3>
        <p className="mt-1 text-sm text-slate-400">
          Documents are always stored inside a specific client workspace.
        </p>
      </section>
    )
  }

  return (
    <section id="document-management" className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            Document management
          </p>
          <h2 className="mt-1 text-2xl font-bold text-slate-900">
            Your documents
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Upload and inspect files in {client.name}.
          </p>
        </div>

        <button
          onClick={() => loadDocuments(true)}
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-3 whitespace-pre-wrap rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <span className="flex-1">{error}</span>
          <button onClick={() => setError('')} aria-label="Dismiss error">
            <X size={16} />
          </button>
        </div>
      )}

      {notice && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700">
          <CheckCircle2 size={18} />
          {notice}
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-3">
          <div className="rounded-xl bg-indigo-50 p-3 text-indigo-600">
            <Upload size={21} />
          </div>
          <div>
            <h3 className="font-bold text-slate-900">Upload documents</h3>
            <p className="text-xs text-slate-400">
              PDF, PNG or JPEG · Maximum 25 MB per file
            </p>
          </div>
        </div>

        <label className="flex min-h-36 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-200 bg-slate-50 px-5 py-7 text-center transition hover:border-indigo-300 hover:bg-indigo-50/40">
          <FileImage className="text-indigo-500" size={30} />
          <span className="mt-3 text-sm font-semibold text-slate-700">
            Choose files to upload
          </span>
          <span className="mt-1 text-xs text-slate-400">
            Select one or multiple documents
          </span>
          <input
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            className="hidden"
            onChange={handleFileSelection}
            disabled={uploading}
          />
        </label>

        {selectedFiles.length > 0 && (
          <div className="mt-4 space-y-2">
            <div className="flex items-center justify-between">
              <p className="text-xs font-semibold text-slate-600">
                Selected files ({selectedFiles.length})
              </p>
              <button
                onClick={() => setSelectedFiles([])}
                disabled={uploading}
                className="text-xs font-medium text-red-500"
              >
                Clear selection
              </button>
            </div>

            {selectedFiles.map((file, index) => (
              <div key={`${file.name}-${file.size}-${index}`} className="flex items-center justify-between rounded-lg bg-slate-50 px-3 py-2">
                <div className="flex min-w-0 items-center gap-2">
                  <FileText size={16} className="shrink-0 text-indigo-500" />
                  <span className="truncate text-sm text-slate-700">{file.name}</span>
                  <span className="shrink-0 text-xs text-slate-400">{formatSize(file.size)}</span>
                </div>
                <button
                  onClick={() => setSelectedFiles((current) => current.filter((_, i) => i !== index))}
                  disabled={uploading}
                  className="ml-2 text-slate-400 hover:text-red-600"
                  aria-label={`Remove ${file.name}`}
                >
                  <X size={16} />
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-slate-400">
            Files are processed in the background.
          </p>
          <button
            onClick={uploadFiles}
            disabled={uploading || selectedFiles.length === 0}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {uploading ? (
              <>
                <LoaderCircle size={17} className="animate-spin" />
                Uploading...
              </>
            ) : (
              <>
                <Upload size={17} />
                Upload {selectedFiles.length || ''} {selectedFiles.length === 1 ? 'file' : 'files'}
              </>
            )}
          </button>
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-6">
          <div>
            <h3 className="font-bold text-slate-900">Workspace files</h3>
            <p className="mt-1 text-xs text-slate-400">
              {documents.length} document(s) · Status refreshes every 5 seconds
            </p>
          </div>
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Clock3 size={15} />
            Background processing
          </div>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-400">
            <LoaderCircle size={18} className="animate-spin" />
            Loading workspace files...
          </div>
        ) : documents.length === 0 ? (
          <div className="px-6 py-14 text-center">
            <FileText className="mx-auto text-slate-300" size={34} />
            <p className="mt-3 font-semibold text-slate-700">No documents yet</p>
            <p className="mt-1 text-sm text-slate-400">
              Upload an invoice, agreement or scanned document to get started.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-left">
              <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                <tr>
                  <th className="px-6 py-4">Document</th>
                  <th className="px-4 py-4">Uploaded</th>
                  <th className="px-4 py-4">Extraction</th>
                  <th className="px-4 py-4">Indexing</th>
                  <th className="px-4 py-4">Overall status</th>
                  <th className="px-6 py-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((document) => (
                  <tr key={document.id} className="hover:bg-slate-50/70">
                    <td className="px-6 py-4">
                      <div className="flex items-center gap-3">
                        <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600">
                          <FileText size={17} />
                        </div>
                        <div>
                          <p className="max-w-[220px] truncate text-sm font-semibold text-slate-700">
                            {document.filename}
                          </p>
                          <p className="mt-1 text-xs text-slate-400">
                            {formatSize(document.size_bytes)} · ID {document.id}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-4 text-xs text-slate-500">
                      {formatDate(document.created_at)}
                    </td>
                    <td className="px-4 py-4">
                      <Status value={document.extraction_status} />
                    </td>
                    <td className="px-4 py-4">
                      <Status value={document.indexing_status} />
                    </td>
                    <td className="px-4 py-4">
                      <Status value={document.status} />
                    </td>
                    <td className="px-6 py-4">
                      <div className="flex flex-wrap gap-3">
                        <button
                          onClick={() => openPage(document, 1)}
                          disabled={document.status !== 'Ready' || document.extraction_status !== 'Ready'}
                          className="whitespace-nowrap text-xs font-semibold text-slate-600 hover:text-indigo-700 disabled:cursor-not-allowed disabled:text-slate-300"
                        >
                          View transcription
                        </button>

                        {document.extraction_status === 'Ready' && (
                          <button
                            onClick={() => {
                              setInvoiceDocument(document)
                              setPageDocument(null)
                              setPageData(null)
                            }}
                            className="inline-flex items-center gap-1 whitespace-nowrap text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                          >
                            <ReceiptText size={14} />
                            Invoice details
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {invoiceDocument && (
        <div className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h3 className="text-lg font-bold text-slate-900">
              Invoice intelligence
            </h3>
            <button
              onClick={() => setInvoiceDocument(null)}
              className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-500 hover:bg-slate-50"
            >
              Close invoice
            </button>
          </div>

          <InvoiceDetails
            firm={firm}
            client={client}
            document={invoiceDocument}
            onOpenEvidence={(evidence) => {
              setInvoiceDocument(null)
              openPage(
                invoiceDocument,
                evidence.page_number || 1
              )
            }}
          />
        </div>
      )}

      {pageDocument && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
                Source evidence
              </p>
              <h3 className="mt-1 font-bold text-slate-900">
                {pageDocument.filename}
              </h3>
              <p className="mt-1 text-xs text-slate-400">
                Document ID: {pageDocument.id}
              </p>
            </div>
            <button
              onClick={() => {
                setPageDocument(null)
                setPageData(null)
              }}
              className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              aria-label="Close evidence"
            >
              <X size={18} />
            </button>
          </div>

          <div className="mt-5 flex flex-wrap items-end gap-3">
            <div>
              <label htmlFor="pageNumber" className="mb-1 block text-xs font-medium text-slate-500">
                Page number
              </label>
              <input
                id="pageNumber"
                type="number"
                min="1"
                value={pageNumber}
                onChange={(event) => setPageNumber(Number(event.target.value))}
                className="w-28 rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none focus:border-indigo-500"
              />
            </div>
            <button
              onClick={openSelectedPage}
              disabled={pageLoading || pageNumber < 1}
              className="rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              Open page
            </button>
          </div>

          {pageLoading ? (
            <div className="flex items-center gap-2 py-8 text-sm text-slate-400">
              <LoaderCircle size={18} className="animate-spin" />
              Loading extracted evidence...
            </div>
          ) : pageData ? (
            <div className="mt-5 space-y-4">
              <div className="flex flex-wrap gap-2 text-xs text-slate-500">
                <span className="rounded-lg bg-slate-100 px-3 py-1.5">
                  Page {pageData.page_number}
                </span>
                <span className="rounded-lg bg-slate-100 px-3 py-1.5">
                  Method: {pageData.extraction_method || 'Not specified'}
                </span>
              </div>

              {pageData.warnings && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
                  <strong>Review warnings:</strong>
                  <pre className="mt-1 whitespace-pre-wrap font-sans">
                    {pageData.warnings}
                  </pre>
                </div>
              )}

              <div className="rounded-xl border border-slate-200 bg-slate-50 p-5">
                <h4 className="mb-3 text-sm font-bold text-slate-700">
                  Extracted page transcription
                </h4>
                <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-7 text-slate-700">
                  {pageData.extracted_text || 'No extracted text available.'}
                </pre>
              </div>

              {pageData.blocks_json && (
                <details className="rounded-xl border border-slate-200 p-4">
                  <summary className="cursor-pointer text-sm font-semibold text-slate-700">
                    Inspect text blocks and bounding boxes
                  </summary>
                  <pre className="mt-3 overflow-x-auto whitespace-pre-wrap text-xs text-slate-500">
                    {pageData.blocks_json}
                  </pre>
                </details>
              )}
            </div>
          ) : null}
        </div>
      )}
    </section>
  )
}
