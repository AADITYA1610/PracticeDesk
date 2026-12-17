
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Activity,
  ArrowUpRight,
  BriefcaseBusiness,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Clock3,
  FileCheck2,
  FileText,
  FolderOpen,
  LayoutDashboard,
  LoaderCircle,
  LogOut,
  Menu,
  Plus,
  ShieldCheck,
  Upload,
  Users,
  X,
  AlertCircle,
  Bot,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import api, { getApiError } from '../services/api'
import DocumentsPanel from './DocumentsPanel'
import AIAssistant from '../components/AIAssistant'

import FirmMembersPanel from '../components/FirmMembersPanel'

const navigation = [
  { label: 'Overview', icon: LayoutDashboard },
  { label: 'Documents', icon: FolderOpen },
  { label: 'AI Assistant', icon: Bot },
  { label: 'Team', icon: Users },
]

function StatusBadge({ status }) {
  const styles = {
    Ready: 'bg-emerald-50 text-emerald-700',
    Queued: 'bg-amber-50 text-amber-700',
    Processing: 'bg-blue-50 text-blue-700',
    Failed: 'bg-red-50 text-red-700',
  }

  return (
    <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${styles[status] || 'bg-slate-100 text-slate-600'}`}>
      {status || 'Unknown'}
    </span>
  )
}

function StatCard({ title, value, subtitle, icon: Icon, iconClass }) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500">{title}</p>
          <p className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {value}
          </p>
        </div>
        <div className={`rounded-xl p-3 ${iconClass}`}>
          <Icon size={21} />
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-400">{subtitle}</p>
    </div>
  )
}

export default function Dashboard() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const [firms, setFirms] = useState([])
  const [firm, setFirm] = useState(null)
  const [clients, setClients] = useState([])
  const [selectedClient, setSelectedClient] = useState(null)
  const [documents, setDocuments] = useState([])

  const [loading, setLoading] = useState(true)
  const [documentsLoading, setDocumentsLoading] = useState(false)
  const [error, setError] = useState('')
  const [clientName, setClientName] = useState('')
  const [creatingClient, setCreatingClient] = useState(false)
  const [showCreateClient, setShowCreateClient] = useState(false)
  const [mobileMenu, setMobileMenu] = useState(false)
  const [activeNavigation, setActiveNavigation] = useState('Overview')

  const loadDocuments = useCallback(async (firmId, clientId, showLoader = false) => {
    if (!firmId || !clientId) {
      setDocuments([])
      return
    }

    if (showLoader) setDocumentsLoading(true)

    try {
      const response = await api.get(
        `/firms/${firmId}/clients/${clientId}/documents`
      )
      setDocuments(response.data)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      if (showLoader) setDocumentsLoading(false)
    }
  }, [])

  useEffect(() => {
    let active = true

    async function initializeDashboard() {
      try {
        setLoading(true)
        setError('')

        const response = await api.get('/auth/me/firms')
        if (!active) return

        setFirms(response.data)

        if (response.data.length > 0) {
          const firstFirm = response.data[0]
          setFirm(firstFirm)

          const clientsResponse = await api.get(
            `/firms/${firstFirm.firm_id}/clients`
          )

          if (!active) return

          setClients(clientsResponse.data)
          setSelectedClient(clientsResponse.data[0] || null)
        }
      } catch (err) {
        if (active) setError(getApiError(err))
      } finally {
        if (active) setLoading(false)
      }
    }

    initializeDashboard()

    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!firm || !selectedClient) {
      setDocuments([])
      return
    }

    loadDocuments(firm.firm_id, selectedClient.id, true)

    const timer = window.setInterval(() => {
      loadDocuments(firm.firm_id, selectedClient.id)
    }, 5000)

    return () => window.clearInterval(timer)
  }, [firm, selectedClient, loadDocuments])

  const stats = useMemo(() => ({
    total: documents.length,
    ready: documents.filter((doc) => doc.status === 'Ready').length,
    processing: documents.filter(
      (doc) => ['Queued', 'Processing'].includes(doc.status)
    ).length,
    failed: documents.filter((doc) => doc.status === 'Failed').length,
  }), [documents])

  const handleCreateClient = async (event) => {
    event.preventDefault()
    if (!firm || !clientName.trim()) return

    try {
      setCreatingClient(true)
      setError('')

      const response = await api.post(
        `/firms/${firm.firm_id}/clients`,
        { name: clientName.trim() }
      )

      const newClient = response.data
      setClients((current) => [newClient, ...current])
      setSelectedClient(newClient)
      setClientName('')
      setShowCreateClient(false)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setCreatingClient(false)
    }
  }

  const changeFirm = async (firmId) => {
    const nextFirm = firms.find(
      (item) => item.firm_id === Number(firmId)
    )

    if (!nextFirm) return

    try {
      setError('')
      setFirm(nextFirm)
      setSelectedClient(null)
      setClients([])
      setDocuments([])
      setActiveNavigation('Overview')

      const response = await api.get(
        `/firms/${nextFirm.firm_id}/clients`
      )

      setClients(response.data)
      setSelectedClient(response.data[0] || null)
    } catch (err) {
      setError(getApiError(err))
      setClients([])
    }
  }

  const handleLogout = () => {
    logout()
    navigate('/login', { replace: true })
  }

  const navigateTo = (label) => {
    setActiveNavigation(label)
    setMobileMenu(false)
    setError('')
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  const greetingName = user?.full_name?.split(' ')[0] || 'there'

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="text-center">
          <LoaderCircle className="mx-auto animate-spin text-indigo-600" size={34} />
          <p className="mt-4 text-sm text-slate-500">
            Preparing your workspace...
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-[#f7f8fc] text-slate-800">
      {mobileMenu && (
        <button
          aria-label="Close navigation"
          onClick={() => setMobileMenu(false)}
          className="fixed inset-0 z-40 bg-slate-950/30 lg:hidden"
        />
      )}

      <aside className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform lg:translate-x-0 ${mobileMenu ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="flex h-20 items-center justify-between border-b border-slate-100 px-6">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-indigo-600 p-2.5 text-white">
              <FileText size={22} />
            </div>
            <div>
              <p className="font-bold tracking-tight text-slate-900">Practice Desk</p>
              <p className="text-[11px] text-slate-400">Document Intelligence</p>
            </div>
          </div>
          <button onClick={() => setMobileMenu(false)} className="lg:hidden">
            <X size={20} />
          </button>
        </div>

        <div className="px-4 py-6">
          <p className="mb-3 px-3 text-[10px] font-bold uppercase tracking-[0.15em] text-slate-400">
            Workspace
          </p>

          <div className="relative">
            <BriefcaseBusiness className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-indigo-600" size={17} />
            <select
              value={firm?.firm_id || ''}
              onChange={(event) => changeFirm(event.target.value)}
              className="w-full appearance-none rounded-xl border border-slate-200 bg-slate-50 py-3 pl-10 pr-9 text-sm font-semibold text-slate-700 outline-none focus:border-indigo-400"
            >
              {firms.map((item) => (
                <option key={item.firm_id} value={item.firm_id}>
                  {item.firm_name}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400" size={16} />
          </div>

          <p className="mb-3 mt-8 px-3 text-[10px] font-bold uppercase tracking-[0.15em] text-slate-400">
            Menu
          </p>

          <nav className="space-y-1">
            {navigation
              .filter((item) =>
                item.label !== 'Team' || ['owner', 'admin'].includes(firm?.role)
              )
              .map((item) => {
              const Icon = item.icon
              const active = activeNavigation === item.label

              return (
                <button
                  key={item.label}
                  onClick={() => navigateTo(item.label)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-sm font-medium transition ${active ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'}`}
                >
                  <Icon size={18} />
                  {item.label}
                </button>
              )
            })}
          </nav>
        </div>

        <div className="mt-auto border-t border-slate-100 p-4">
          <div className="mb-3 flex items-center gap-3 rounded-xl bg-slate-50 p-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-100 text-sm font-bold text-indigo-700">
              {user?.full_name?.charAt(0)?.toUpperCase() || 'U'}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold text-slate-800">
                {user?.full_name}
              </p>
              <p className="truncate text-xs capitalize text-slate-400">
                {firm?.role || 'Member'}
              </p>
            </div>
          </div>

          <button
            onClick={handleLogout}
            className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-slate-500 hover:bg-red-50 hover:text-red-600"
          >
            <LogOut size={17} />
            Sign out
          </button>
        </div>
      </aside>

      <div className="min-h-screen lg:pl-64">
        <header className="sticky top-0 z-30 flex h-20 items-center justify-between border-b border-slate-200 bg-white/90 px-5 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileMenu(true)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            >
              <Menu size={21} />
            </button>
            <div>
              <p className="text-sm font-semibold text-slate-800">
                {activeNavigation}
              </p>
              <p className="hidden text-xs text-slate-400 sm:block">
                Manage your accounting practice
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 rounded-full bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-700 sm:flex">
              <ShieldCheck size={15} />
              Secure workspace
            </div>
            <button
              title="Help"
              className="rounded-xl border border-slate-200 p-2.5 text-slate-500 hover:bg-slate-50"
            >
              <CircleHelp size={18} />
            </button>
            <div className="flex h-9 w-9 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">
              {user?.full_name?.charAt(0)?.toUpperCase() || 'U'}
            </div>
          </div>
        </header>

        <main className="mx-auto max-w-7xl space-y-8 px-5 py-8 sm:px-8">
          {error && (
            <div role="alert" className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
              <AlertCircle className="mt-0.5 shrink-0" size={18} />
              <span className="flex-1">{error}</span>
              <button onClick={() => setError('')} aria-label="Dismiss error">
                <X size={17} />
              </button>
            </div>
          )}

          <div hidden={activeNavigation !== 'Overview'}>
          <section id="overview" className="scroll-mt-24">
            <div className="mb-8 flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
              <div>
                <p className="text-sm font-medium text-indigo-600">YOUR WORKSPACE</p>
                <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
                  Good day, {greetingName}.
                </h1>
                <p className="mt-2 text-sm text-slate-500">
                  Here's what's happening with your documents today.
                </p>
              </div>
              <button
                onClick={() => setShowCreateClient(true)}
                disabled={!firm || !['owner', 'admin'].includes(firm.role)}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-indigo-600/15 transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Plus size={18} />
                Add client workspace
              </button>
            </div>

            <div className="mb-7 flex flex-col gap-3 rounded-2xl border border-indigo-100 bg-gradient-to-r from-indigo-50 to-white p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-indigo-500">Active firm</p>
                <h2 className="mt-1 text-lg font-bold text-slate-900">
                  {firm?.firm_name || 'No firm available'}
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  {firm?.role ? `${firm.role.charAt(0).toUpperCase()}${firm.role.slice(1)} access` : 'No membership found'}
                </p>
              </div>
              <div className="flex items-center gap-2 text-xs font-medium text-emerald-700">
                <CheckCircle2 size={16} />
                Membership verified by backend
              </div>
            </div>

            <div className="mb-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard title="Total documents" value={stats.total} subtitle="In the selected client workspace" icon={FileText} iconClass="bg-indigo-50 text-indigo-600" />
              <StatCard title="Ready documents" value={stats.ready} subtitle="Available for search and questions" icon={FileCheck2} iconClass="bg-emerald-50 text-emerald-600" />
              <StatCard title="Processing" value={stats.processing} subtitle="Queued or currently processing" icon={Clock3} iconClass="bg-amber-50 text-amber-600" />
              <StatCard title="Failed" value={stats.failed} subtitle="Documents requiring attention" icon={AlertCircle} iconClass="bg-red-50 text-red-600" />
            </div>

            <div className="grid gap-6 xl:grid-cols-[1.5fr_1fr]">
              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="font-bold text-slate-900">Client workspaces</h3>
                    <p className="mt-1 text-xs text-slate-400">
                      Select a client to view its documents.
                    </p>
                  </div>
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
                    {clients.length} clients
                  </span>
                </div>

                {clients.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-300 px-5 py-10 text-center">
                    <Users className="mx-auto text-slate-300" size={30} />
                    <p className="mt-3 font-semibold text-slate-700">No client workspaces yet</p>
                    <p className="mx-auto mt-1 max-w-sm text-sm text-slate-400">
                      Create your first client workspace to start organizing documents.
                    </p>
                    {firm && ['owner', 'admin'].includes(firm.role) && (
                      <button
                        onClick={() => setShowCreateClient(true)}
                        className="mt-5 inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
                      >
                        <Plus size={16} />
                        Create first client
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="space-y-2">
                    {clients.map((client) => (
                      <button
                        key={client.id}
                        onClick={() => setSelectedClient(client)}
                        className={`flex w-full items-center justify-between rounded-xl border p-4 text-left transition ${selectedClient?.id === client.id ? 'border-indigo-200 bg-indigo-50/70' : 'border-slate-100 hover:border-slate-200 hover:bg-slate-50'}`}
                      >
                        <div className="flex min-w-0 items-center gap-3">
                          <div className={`rounded-xl p-2.5 ${selectedClient?.id === client.id ? 'bg-indigo-100 text-indigo-700' : 'bg-slate-100 text-slate-500'}`}>
                            <BriefcaseBusiness size={19} />
                          </div>
                          <div className="min-w-0">
                            <p className="truncate text-sm font-semibold text-slate-800">{client.name}</p>
                            <p className="mt-1 text-xs text-slate-400">Client workspace · #{client.id}</p>
                          </div>
                        </div>
                        {selectedClient?.id === client.id && (
                          <CheckCircle2 className="shrink-0 text-indigo-600" size={19} />
                        )}
                      </button>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                <div className="mb-5">
                  <h3 className="font-bold text-slate-900">Quick actions</h3>
                  <p className="mt-1 text-xs text-slate-400">Common document workflows.</p>
                </div>
                <div className="space-y-3">
                  <button
                    onClick={() => navigateTo('Documents')}
                    disabled={!selectedClient}
                    className="flex w-full items-center gap-4 rounded-xl border border-slate-200 p-4 text-left transition hover:border-indigo-200 hover:bg-indigo-50/50 disabled:opacity-50"
                  >
                    <div className="rounded-xl bg-indigo-50 p-3 text-indigo-600"><Upload size={20} /></div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-800">Upload documents</p>
                      <p className="mt-1 text-xs text-slate-400">Add PDFs and scanned invoices</p>
                    </div>
                    <ArrowUpRight size={17} className="text-slate-400" />
                  </button>

                  <button
                    onClick={() => navigateTo('Documents')}
                    className="flex w-full items-center gap-4 rounded-xl border border-slate-200 p-4 text-left transition hover:border-indigo-200 hover:bg-indigo-50/50"
                  >
                    <div className="rounded-xl bg-emerald-50 p-3 text-emerald-600"><FolderOpen size={20} /></div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-800">Browse documents</p>
                      <p className="mt-1 text-xs text-slate-400">Review files and processing status</p>
                    </div>
                    <ArrowUpRight size={17} className="text-slate-400" />
                  </button>

                  <button
                    onClick={() => navigateTo('AI Assistant')}
                    disabled={!selectedClient}
                    className="flex w-full items-center gap-4 rounded-xl border border-slate-200 p-4 text-left transition hover:border-indigo-200 hover:bg-indigo-50/50 disabled:opacity-50"
                  >
                    <div className="rounded-xl bg-violet-50 p-3 text-violet-600"><Activity size={20} /></div>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-slate-800">Ask your documents</p>
                      <p className="mt-1 text-xs text-slate-400">Get answers with page citations</p>
                    </div>
                    <ArrowUpRight size={17} className="text-slate-400" />
                  </button>
                </div>
              </section>
            </div>

            <section className="mt-7 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-6">
                <div>
                  <h3 className="font-bold text-slate-900">Recent documents</h3>
                  <p className="mt-1 text-xs text-slate-400">
                    {selectedClient ? `Files in ${selectedClient.name}` : 'Select a client workspace to view files'}
                  </p>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400">
                  <Activity size={15} />
                  Live from your workspace
                </div>
              </div>

              {!selectedClient ? (
                <div className="px-6 py-12 text-center text-sm text-slate-400">
                  Create or select a client workspace to get started.
                </div>
              ) : documentsLoading ? (
                <div className="flex items-center justify-center gap-3 px-6 py-12 text-sm text-slate-400">
                  <LoaderCircle className="animate-spin" size={18} />
                  Loading documents...
                </div>
              ) : documents.length === 0 ? (
                <div className="px-6 py-12 text-center">
                  <FileText className="mx-auto text-slate-300" size={32} />
                  <p className="mt-3 font-semibold text-slate-700">No documents uploaded</p>
                  <p className="mt-1 text-sm text-slate-400">
                    Uploaded files will appear here with their processing status.
                  </p>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[650px] text-left">
                    <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="px-6 py-4">Document</th>
                        <th className="px-6 py-4">Uploaded</th>
                        <th className="px-4 py-4">Extraction</th>
                        <th className="px-4 py-4">Indexing</th>
                        <th className="px-6 py-4">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {documents.slice(0, 8).map((document) => (
                        <tr key={document.id} className="hover:bg-slate-50/70">
                          <td className="px-6 py-4">
                            <div className="flex items-center gap-3">
                              <div className="rounded-lg bg-indigo-50 p-2 text-indigo-600"><FileText size={17} /></div>
                              <div>
                                <p className="max-w-[240px] truncate text-sm font-semibold text-slate-700">{document.filename}</p>
                                <p className="mt-1 text-xs text-slate-400">{((document.size_bytes || 0) / 1024).toFixed(1)} KB</p>
                              </div>
                            </div>
                          </td>
                          <td className="px-6 py-4 text-sm text-slate-500">
                            {document.created_at ? new Date(document.created_at).toLocaleDateString('en-IN') : '—'}
                          </td>
                          <td className="px-4 py-4 text-xs text-slate-500">{document.extraction_status}</td>
                          <td className="px-4 py-4 text-xs text-slate-500">{document.indexing_status}</td>
                          <td className="px-6 py-4"><StatusBadge status={document.status} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </section>
          </div>

          <section id="document-management" hidden={activeNavigation !== 'Documents'} className="min-h-[calc(100vh-10rem)]">
            <DocumentsPanel key={`${firm?.firm_id}-${selectedClient?.id}`} firm={firm} client={selectedClient} />
          </section>

          <section hidden={activeNavigation !== 'AI Assistant'} className="min-h-[calc(100vh-10rem)]">
            <AIAssistant
              key={`${firm?.firm_id}-${selectedClient?.id}`}
              firm={firm}
              client={selectedClient}
              documents={documents}
            />
          </section>

          {firm && ['owner', 'admin'].includes(firm.role) && (
            <section id="firm-members" hidden={activeNavigation !== 'Team'} className="min-h-[calc(100vh-10rem)]">
              <FirmMembersPanel
                key={firm.firm_id}
                firm={firm}
                clients={clients}
              />
            </section>
          )}

          <p className="pt-2 text-center text-xs text-slate-400">
            Practice Desk · Secure document intelligence for accounting practices
          </p>
        </main>
      </div>

      {showCreateClient && (
        <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/40 px-5 py-8">
          <div className="w-full max-w-md rounded-2xl bg-white p-7 shadow-2xl">
            <div className="mb-6 flex items-start justify-between">
              <div>
                <div className="mb-3 inline-flex rounded-xl bg-indigo-50 p-3 text-indigo-600">
                  <Users size={21} />
                </div>
                <h2 className="text-xl font-bold text-slate-900">Add client workspace</h2>
                <p className="mt-1 text-sm text-slate-500">
                  Create a separate workspace for a client.
                </p>
              </div>
              <button
                onClick={() => setShowCreateClient(false)}
                className="rounded-lg p-2 text-slate-400 hover:bg-slate-100"
              >
                <X size={19} />
              </button>
            </div>

            <form onSubmit={handleCreateClient}>
              <label htmlFor="clientName" className="mb-2 block text-sm font-medium text-slate-700">
                Client or business name
              </label>
              <input
                id="clientName"
                autoFocus
                required
                minLength={2}
                maxLength={200}
                value={clientName}
                onChange={(event) => setClientName(event.target.value)}
                placeholder="e.g. Juniper Transit"
                className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10"
              />

              <div className="mt-6 flex justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setShowCreateClient(false)}
                  className="rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creatingClient || !clientName.trim()}
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {creatingClient && <LoaderCircle className="animate-spin" size={16} />}
                  {creatingClient ? 'Creating...' : 'Create workspace'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
