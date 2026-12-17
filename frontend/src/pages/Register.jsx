import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FileText, UserRound, Mail, LockKeyhole, Building2, KeyRound, ArrowRight } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getApiError } from '../services/api'

export default function Register() {
  const navigate = useNavigate()
  const { register } = useAuth()
  const [mode, setMode] = useState('create')
  const [form, setForm] = useState({ full_name: '', email: '', password: '', firm_name: '', invitation_code: '' })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const update = (e) => setForm(p => ({ ...p, [e.target.name]: e.target.value }))
  const submit = async (e) => {
    e.preventDefault(); setError(''); setSubmitting(true)
    try { await register({ ...form, mode, firm_name: mode === 'create' ? form.firm_name : null, invitation_code: mode === 'join' ? form.invitation_code : null }); navigate('/dashboard', { replace: true }) }
    catch (err) { setError(getApiError(err)) } finally { setSubmitting(false) }
  }
  const fields = [
    { name: 'full_name', label: 'Full name', type: 'text', icon: UserRound, placeholder: 'Your full name' },
    { name: 'email', label: 'Email address', type: 'email', icon: Mail, placeholder: 'you@company.com' },
    { name: 'password', label: 'Password', type: 'password', icon: LockKeyhole, placeholder: 'At least 8 characters' },
  ]
  return <div className="min-h-screen bg-[#f7f8fc] px-6 py-12"><div className="mx-auto max-w-lg">
    <Link to="/" className="mb-10 flex items-center justify-center gap-3"><div className="rounded-xl bg-indigo-600 p-3 text-white"><FileText size={24}/></div><div><p className="text-xl font-bold text-slate-900">Practice Desk</p><p className="text-xs text-slate-500">Document Intelligence</p></div></Link>
    <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-xl sm:p-10">
      <p className="text-sm font-semibold tracking-wider text-indigo-600">GET STARTED</p><h1 className="mt-3 text-3xl font-bold text-slate-900">Create your account</h1><p className="mt-3 text-sm text-slate-500">Create a new firm or join an existing firm with an invitation.</p>
      <div className="mt-6 grid grid-cols-2 gap-2 rounded-xl bg-slate-100 p-1"><button type="button" onClick={()=>setMode('create')} className={`rounded-lg px-3 py-3 text-sm font-semibold ${mode==='create'?'bg-white text-indigo-700 shadow-sm':'text-slate-500'}`}>Create a firm</button><button type="button" onClick={()=>setMode('join')} className={`rounded-lg px-3 py-3 text-sm font-semibold ${mode==='join'?'bg-white text-indigo-700 shadow-sm':'text-slate-500'}`}>Join a firm</button></div>
      <form onSubmit={submit} className="mt-6 space-y-5">{fields.map(f=>{const Icon=f.icon;return <div key={f.name}><label htmlFor={f.name} className="mb-2 block text-sm font-medium text-slate-700">{f.label}</label><div className="relative"><Icon className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18}/><input id={f.name} name={f.name} type={f.type} required minLength={f.name==='password'?8:2} maxLength={f.name==='password'?128:255} value={form[f.name]} onChange={update} placeholder={f.placeholder} autoComplete={f.name==='password'?'new-password':f.name==='full_name'?'name':'email'} className="w-full rounded-xl border border-slate-200 py-3.5 pl-11 pr-4 text-sm outline-none focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10"/></div></div>})}
      {mode==='create'?<div><label htmlFor="firm_name" className="mb-2 block text-sm font-medium text-slate-700">New accounting firm name</label><div className="relative"><Building2 className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18}/><input id="firm_name" name="firm_name" required minLength={2} maxLength={200} value={form.firm_name} onChange={update} placeholder="Your firm or practice name" className="w-full rounded-xl border border-slate-200 py-3.5 pl-11 pr-4 text-sm outline-none focus:border-indigo-500"/></div><p className="mt-2 text-xs text-slate-400">You'll become the owner of this new firm.</p></div>:<div><label htmlFor="invitation_code" className="mb-2 block text-sm font-medium text-slate-700">Invitation code</label><div className="relative"><KeyRound className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18}/><input id="invitation_code" name="invitation_code" required minLength={20} value={form.invitation_code} onChange={update} placeholder="Paste the code shared by your firm owner" className="w-full rounded-xl border border-slate-200 py-3.5 pl-11 pr-4 text-sm outline-none focus:border-indigo-500"/></div><p className="mt-2 text-xs text-slate-400">The invitation is tied to your email address and expires after 7 days.</p></div>}
      {error&&<div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}<button type="submit" disabled={submitting} className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60">{submitting?'Please wait...':mode==='create'?'Create firm and account':'Join firm and create account'}{!submitting&&<ArrowRight size={17}/>}</button></form>
      <p className="mt-8 text-center text-sm text-slate-500">Already registered? <Link to="/login" className="font-semibold text-indigo-600">Sign in</Link></p>
    </div></div></div>
}
