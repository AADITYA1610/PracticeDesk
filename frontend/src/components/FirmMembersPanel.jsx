import { useEffect, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  UserPlus,
  UserRound,
  Users,
} from 'lucide-react'
import api, { getApiError } from '../services/api'

export default function FirmMembersPanel({ firm, clients = [] }) {
  const [members, setMembers] = useState([])
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('accountant')
  const [selectedUserId, setSelectedUserId] = useState('')
  const [selectedClientId, setSelectedClientId] = useState('')
  const [loading, setLoading] = useState(false)
  const [adding, setAdding] = useState(false)
  const [assigning, setAssigning] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [invitationCode, setInvitationCode] = useState('')

  const canManage = ['owner', 'admin'].includes(firm?.role)

  const loadMembers = async () => {
    if (!firm?.firm_id) return

    try {
      setLoading(true)
      setError('')
      const response = await api.get(`/firms/${firm.firm_id}/members`)
      setMembers(response.data)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadMembers()
  }, [firm?.firm_id])

  const handleAddMember = async (event) => {
    event.preventDefault()
    if (!email.trim()) return

    try {
      setAdding(true)
      setError('')
      setSuccess('')

      const response = await api.post(`/firms/${firm.firm_id}/invitations`, {
        email: email.trim().toLowerCase(),
        role,
      })

      setInvitationCode(response.data.invitation_code)
      setEmail('')
      setRole('accountant')
      setSuccess(`Invitation created for ${response.data.email}. Share the code below; it expires in 7 days.`)
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setAdding(false)
    }
  }

  const handleAssign = async (event) => {
    event.preventDefault()
    if (!selectedUserId || !selectedClientId) return

    try {
      setAssigning(true)
      setError('')
      setSuccess('')

      const response = await api.post(
        `/firms/${firm.firm_id}/clients/${selectedClientId}/assign`,
        { user_id: Number(selectedUserId) }
      )

      const message = response.data?.message
      setSuccess(
        message === 'User is already assigned'
          ? 'This member already has access to that workspace.'
          : 'Member assigned to the client workspace successfully.'
      )
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setAssigning(false)
    }
  }

  if (!canManage) {
    return (
      <section className="rounded-2xl border border-slate-200 bg-white p-6">
        <div className="flex items-center gap-3 text-slate-600">
          <ShieldCheck size={22} />
          <div>
            <h2 className="font-semibold">Team management</h2>
            <p className="mt-1 text-sm text-slate-500">
              Only firm owners and admins can manage team members.
            </p>
          </div>
        </div>
      </section>
    )
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-sm font-medium text-indigo-600">FIRM ADMINISTRATION</p>
        <h2 className="mt-2 text-2xl font-bold text-slate-900">Team management</h2>
        <p className="mt-2 text-sm text-slate-500">
          Add people to your firm and control which client workspaces they can access.
        </p>
      </div>

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          <AlertCircle size={18} className="mt-0.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div role="status" className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-700">
          <CheckCircle2 size={18} className="mt-0.5 shrink-0" />
          <span>{success}</span>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5 flex items-center gap-3">
            <div className="rounded-xl bg-indigo-50 p-3 text-indigo-600">
              <UserPlus size={21} />
            </div>
            <div>
              <h3 className="font-bold text-slate-900">Invite a team member</h3>
              <p className="mt-1 text-xs text-slate-500">Invite someone to create an account and join this firm.</p>
            </div>
          </div>

          <form onSubmit={handleAddMember} className="space-y-4">
            <div>
              <label htmlFor="memberEmail" className="mb-2 block text-sm font-medium text-slate-700">
                Member email
              </label>
              <input
                id="memberEmail"
                type="email"
                required
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="accountant@example.com"
                className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10"
              />
            </div>

            <div>
              <label htmlFor="memberRole" className="mb-2 block text-sm font-medium text-slate-700">
                Firm role
              </label>
              <select
                id="memberRole"
                value={role}
                onChange={(event) => setRole(event.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500"
              >
                <option value="accountant">Accountant</option>
                <option value="viewer">Viewer</option>
              </select>
            </div>

            <p className="text-xs leading-5 text-slate-400">
              The invitation is tied to this email. They choose ‘Join a firm’ during registration and enter the code.
            </p>

            <button
              type="submit"
              disabled={adding || !email.trim()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {adding && <LoaderCircle className="animate-spin" size={17} />}
              {adding ? 'Adding member...' : 'Add member'}
            </button>
          </form>
          {invitationCode && (
            <div className="mt-5 rounded-xl border border-indigo-200 bg-indigo-50 p-4">
              <p className="text-sm font-semibold text-indigo-900">Invitation code</p>
              <p className="mt-2 break-all font-mono text-sm text-indigo-800">{invitationCode}</p>
              <button type="button" onClick={() => navigator.clipboard.writeText(invitationCode)} className="mt-3 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white">Copy invitation code</button>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="mb-5 flex items-center gap-3">
            <div className="rounded-xl bg-emerald-50 p-3 text-emerald-600">
              <ShieldCheck size={21} />
            </div>
            <div>
              <h3 className="font-bold text-slate-900">Client access assignment</h3>
              <p className="mt-1 text-xs text-slate-500">Give a member access to a specific client.</p>
            </div>
          </div>

          <form onSubmit={handleAssign} className="space-y-4">
            <div>
              <label htmlFor="assignMember" className="mb-2 block text-sm font-medium text-slate-700">
                Team member
              </label>
              <select
                id="assignMember"
                required
                value={selectedUserId}
                onChange={(event) => setSelectedUserId(event.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500"
              >
                <option value="">Select a member</option>
                {members
                  .filter((member) => ['accountant', 'viewer'].includes(member.role))
                  .map((member) => (
                    <option key={member.user_id} value={member.user_id}>
                      {member.full_name} ({member.email})
                    </option>
                  ))}
              </select>
            </div>

            <div>
              <label htmlFor="assignClient" className="mb-2 block text-sm font-medium text-slate-700">
                Client workspace
              </label>
              <select
                id="assignClient"
                required
                value={selectedClientId}
                onChange={(event) => setSelectedClientId(event.target.value)}
                className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500"
              >
                <option value="">Select a client</option>
                {clients.map((client) => (
                  <option key={client.id} value={client.id}>{client.name}</option>
                ))}
              </select>
            </div>

            <p className="text-xs leading-5 text-slate-400">
              Members can access only assigned client workspaces. Owners and admins retain firm-wide access.
            </p>

            <button
              type="submit"
              disabled={assigning || !selectedUserId || !selectedClientId}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {assigning && <LoaderCircle className="animate-spin" size={17} />}
              {assigning ? 'Assigning...' : 'Assign client access'}
            </button>
          </form>
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 p-6">
          <div>
            <h3 className="font-bold text-slate-900">Firm members</h3>
            <p className="mt-1 text-xs text-slate-500">
              People registered as members of {firm?.firm_name}.
            </p>
          </div>
          <button
            type="button"
            onClick={loadMembers}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-50 disabled:opacity-60"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="flex items-center justify-center gap-2 p-10 text-sm text-slate-400">
            <LoaderCircle className="animate-spin" size={18} />
            Loading firm members...
          </div>
        ) : members.length === 0 ? (
          <div className="p-10 text-center">
            <Users className="mx-auto text-slate-300" size={30} />
            <p className="mt-3 font-semibold text-slate-700">No members found</p>
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {members.map((member) => (
              <div key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 p-5">
                <div className="flex min-w-0 items-center gap-3">
                  <div className="rounded-full bg-indigo-50 p-3 text-indigo-600">
                    <UserRound size={19} />
                  </div>
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-800">{member.full_name}</p>
                    <p className="truncate text-xs text-slate-400">{member.email}</p>
                  </div>
                </div>
                <span className="rounded-full bg-slate-100 px-3 py-1.5 text-xs font-semibold capitalize text-slate-600">
                  {member.role}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  )
}
