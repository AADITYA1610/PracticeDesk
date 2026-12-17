
import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileText,
  LoaderCircle,
  RefreshCw,
} from 'lucide-react'
import api, { getApiError } from '../services/api'

function Field({ label, field, onEvidence }) {
  const value = field?.value
  const status = field?.status || 'missing'

  return (
    <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
      <p className="text-xs font-medium text-slate-400">{label}</p>
      <p className="mt-1 break-words text-sm font-semibold text-slate-800">
        {value === null || value === undefined || value === ''
          ? status === 'ambiguous' ? 'Needs review' : 'Not found'
          : value}
      </p>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className={`text-[10px] font-semibold uppercase ${
          status === 'found'
            ? 'text-emerald-600'
            : 'text-amber-600'
        }`}>
          {status}
        </span>
        {field?.evidence?.length > 0 && (
          <button
            onClick={() => onEvidence(field.evidence[0])}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            Page {field.evidence[0].page_number} evidence
          </button>
        )}
      </div>
    </div>
  )
}

function money(value, currency = 'INR') {
  if (value === null || value === undefined || value === '') return '—'

  const amount = Number(value)
  if (!Number.isFinite(amount)) return String(value)

  try {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency,
      maximumFractionDigits: 2,
    }).format(amount)
  } catch {
    return `${currency} ${amount.toFixed(2)}`
  }
}

export default function InvoiceDetails({
  firm,
  client,
  document,
  onOpenEvidence,
}) {
  const [invoice, setInvoice] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [showAllRows, setShowAllRows] = useState(false)

  useEffect(() => {
    let active = true

    async function loadInvoice() {
      setLoading(true)
      setError('')
      setInvoice(null)

      try {
        const response = await api.get(
          `/firms/${firm.firm_id}/clients/${client.id}/documents/${document.id}/invoice`
        )

        if (active) setInvoice(response.data)
      } catch (err) {
        if (active) setError(getApiError(err))
      } finally {
        if (active) setLoading(false)
      }
    }

    loadInvoice()

    return () => {
      active = false
    }
  }, [firm?.firm_id, client?.id, document?.id])

  const retry = async () => {
    setLoading(true)
    setError('')

    try {
      const response = await api.get(
        `/firms/${firm.firm_id}/clients/${client.id}/documents/${document.id}/invoice`
      )
      setInvoice(response.data)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setLoading(false)
    }
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-2xl border border-slate-200 bg-white p-12 text-sm text-slate-500">
        <LoaderCircle size={20} className="animate-spin" />
        Extracting structured invoice information...
      </div>
    )
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-red-200 bg-white p-6">
        <div className="flex items-start gap-3 text-sm text-red-700">
          <AlertCircle size={20} className="shrink-0" />
          <div className="flex-1">
            <p className="font-semibold">Invoice information unavailable</p>
            <p className="mt-1">{error}</p>
            <button
              onClick={retry}
              className="mt-3 inline-flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 font-semibold hover:bg-red-100"
            >
              <RefreshCw size={14} />
              Retry
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (!invoice) return null

  const currency = invoice.currency?.value || 'INR'
  const items = invoice.line_items || []
  const visibleItems = showAllRows ? items : items.slice(0, 8)
  const flags = invoice.flags || []
  const summary = invoice.summary || {}

  return (
    <div className="space-y-5">
      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              Structured invoice extraction
            </p>
            <h3 className="mt-1 text-xl font-bold text-slate-900">
              {invoice.filename}
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Document ID: {invoice.document_id}
            </p>
          </div>

          <span className="rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700">
            <CheckCircle2 size={13} className="mr-1 inline" />
            Extraction ready
          </span>
        </div>

        <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <Field
            label="Vendor"
            field={invoice.vendor}
            onEvidence={onOpenEvidence}
          />
          <Field
            label="Invoice number"
            field={invoice.invoice_number}
            onEvidence={onOpenEvidence}
          />
          <Field
            label="Invoice date"
            field={invoice.invoice_date}
            onEvidence={onOpenEvidence}
          />
          <Field
            label="Currency"
            field={invoice.currency}
            onEvidence={onOpenEvidence}
          />
          <Field
            label="Invoice total"
            field={invoice.total_amount}
            onEvidence={onOpenEvidence}
          />
          <div className="rounded-xl border border-indigo-100 bg-indigo-50 p-4">
            <p className="text-xs font-medium text-indigo-500">
              Extracted line items
            </p>
            <p className="mt-1 text-2xl font-bold text-indigo-900">
              {items.length}
            </p>
            <p className="mt-1 text-xs text-indigo-600">
              Across all processed pages
            </p>
          </div>
        </div>
      </div>

      {flags.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50 p-5">
          <div className="flex items-center gap-2 font-bold text-amber-900">
            <AlertCircle size={18} />
            Items requiring attention ({flags.length})
          </div>

          <div className="mt-3 space-y-2">
            {flags.map((flag, index) => (
              <div
                key={`${flag.code}-${index}`}
                className="rounded-lg border border-amber-100 bg-white/80 p-3"
              >
                <p className="text-sm font-semibold text-amber-900">
                  {flag.code?.replaceAll('_', ' ') || 'Review required'}
                </p>
                <p className="mt-1 text-sm text-amber-800">
                  {flag.message}
                </p>
                {flag.evidence?.[0] && (
                  <button
                    onClick={() => onOpenEvidence(flag.evidence[0])}
                    className="mt-2 text-xs font-semibold text-indigo-600"
                  >
                    View source · Page {flag.evidence[0].page_number}
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-5">
          <div>
            <h3 className="font-bold text-slate-900">Invoice line items</h3>
            <p className="mt-1 text-xs text-slate-400">
              Extracted descriptions, quantities and amounts
            </p>
          </div>
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            {items.length} rows
          </span>
        </div>

        {items.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">
            No supported line items were detected. Review the page transcription.
          </div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="px-5 py-3">SKU</th>
                    <th className="px-5 py-3">Description</th>
                    <th className="px-4 py-3 text-right">Quantity</th>
                    <th className="px-4 py-3 text-right">Unit price</th>
                    <th className="px-4 py-3 text-right">Tax</th>
                    <th className="px-5 py-3 text-right">Amount</th>
                    <th className="px-4 py-3">Source</th>
                  </tr>
                </thead>

                <tbody className="divide-y divide-slate-100">
                  {visibleItems.map((item, index) => (
                    <tr
                      key={`${item.sku || 'row'}-${index}`}
                      className="hover:bg-slate-50"
                    >
                      <td className="px-5 py-3 text-xs font-semibold text-slate-500">
                        {item.sku || '—'}
                      </td>
                      <td className="max-w-[260px] px-5 py-3 text-sm text-slate-700">
                        {item.description || '—'}
                      </td>
                      <td className="px-4 py-3 text-right text-sm text-slate-600">
                        {item.quantity ?? '—'}
                      </td>
                      <td className="px-4 py-3 text-right text-sm text-slate-600">
                        {money(item.unit_price, currency)}
                      </td>
                      <td className="px-4 py-3 text-right text-sm text-slate-600">
                        {item.tax_rate || '—'}
                      </td>
                      <td className="px-5 py-3 text-right text-sm font-semibold text-slate-800">
                        {money(item.amount, currency)}
                      </td>
                      <td className="px-4 py-3">
                        {item.evidence && (
                          <button
                            onClick={() => onOpenEvidence(item.evidence)}
                            className="whitespace-nowrap text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                          >
                            Page {item.evidence.page_number}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {items.length > 8 && (
              <button
                onClick={() => setShowAllRows((value) => !value)}
                className="flex w-full items-center justify-center gap-2 border-t border-slate-100 p-3 text-sm font-semibold text-indigo-600 hover:bg-slate-50"
              >
                {showAllRows ? (
                  <>
                    Show fewer rows <ChevronUp size={16} />
                  </>
                ) : (
                  <>
                    Show all {items.length} line items <ChevronDown size={16} />
                  </>
                )}
              </button>
            )}
          </>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 bg-slate-50 p-5">
          <div>
            <p className="text-xs text-slate-400">Printed invoice total</p>
            <p className="mt-1 text-xl font-bold text-slate-900">
              {money(invoice.total_amount?.value, currency)}
            </p>
          </div>
          <div className="text-right">
            <p className="text-xs text-slate-400">Fields requiring review</p>
            <p className="mt-1 font-bold text-slate-800">
              {summary.fields_requiring_review ?? 0}
            </p>
          </div>
        </div>
      </div>

      <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 text-xs leading-5 text-slate-500">
        <FileText size={17} className="mt-0.5 shrink-0 text-indigo-500" />
        Each extracted field and line item retains its source document and page reference.
        Select a page reference to inspect the original transcription.
      </div>
    </div>
  )
}
