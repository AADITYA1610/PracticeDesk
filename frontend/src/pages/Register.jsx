
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  FileText,
  UserRound,
  Mail,
  LockKeyhole,
  Building2,
  ArrowRight,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { getApiError } from '../services/api'

export default function Register() {
  const navigate = useNavigate()
  const { register } = useAuth()

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    password: '',
    firm_name: '',
  })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const updateField = (event) => {
    setForm((previous) => ({
      ...previous,
      [event.target.name]: event.target.value,
    }))
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setError('')
    setSubmitting(true)

    try {
      await register(form)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setSubmitting(false)
    }
  }

  const fields = [
    {
      name: 'full_name',
      label: 'Full name',
      placeholder: 'Your full name',
      icon: UserRound,
      type: 'text',
      autoComplete: 'name',
    },
    {
      name: 'firm_name',
      label: 'Accounting firm name',
      placeholder: 'Your firm or practice name',
      icon: Building2,
      type: 'text',
      autoComplete: 'organization',
    },
    {
      name: 'email',
      label: 'Email address',
      placeholder: 'you@company.com',
      icon: Mail,
      type: 'email',
      autoComplete: 'email',
    },
    {
      name: 'password',
      label: 'Password',
      placeholder: 'At least 8 characters',
      icon: LockKeyhole,
      type: 'password',
      autoComplete: 'new-password',
    },
  ]

  return (
    <div className="min-h-screen bg-[#f7f8fc] px-6 py-12">
      <div className="mx-auto max-w-lg">
        <Link to="/" className="mb-10 flex items-center justify-center gap-3">
          <div className="rounded-xl bg-indigo-600 p-3 text-white">
            <FileText size={24} />
          </div>
          <div>
            <p className="text-xl font-bold text-slate-900">Practice Desk</p>
            <p className="text-xs text-slate-500">Document Intelligence</p>
          </div>
        </Link>

        <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-xl shadow-slate-200/50 sm:p-10">
          <div className="mb-8">
            <p className="text-sm font-semibold tracking-wider text-indigo-600">
              GET STARTED
            </p>
            <h1 className="mt-3 text-3xl font-bold text-slate-900">
              Create your account
            </h1>
            <p className="mt-3 text-sm leading-6 text-slate-500">
              Set up your firm and start organizing your client documents.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-5">
            {fields.map((field) => {
              const Icon = field.icon

              return (
                <div key={field.name}>
                  <label htmlFor={field.name} className="mb-2 block text-sm font-medium text-slate-700">
                    {field.label}
                  </label>
                  <div className="relative">
                    <Icon className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
                    <input
                      id={field.name}
                      name={field.name}
                      type={field.type}
                      required
                      minLength={field.name === 'password' ? 8 : 2}
                      maxLength={field.name === 'password' ? 128 : 200}
                      autoComplete={field.autoComplete}
                      value={form[field.name]}
                      onChange={updateField}
                      placeholder={field.placeholder}
                      className="w-full rounded-xl border border-slate-200 bg-white py-3.5 pl-11 pr-4 text-sm outline-none transition focus:border-indigo-500 focus:ring-4 focus:ring-indigo-500/10"
                    />
                  </div>
                </div>
              )
            })}

            {error && (
              <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-3.5 text-sm font-semibold text-white shadow-lg shadow-indigo-600/20 transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? 'Creating account...' : 'Create account'}
              {!submitting && <ArrowRight size={17} />}
            </button>
          </form>

          <p className="mt-8 text-center text-sm text-slate-500">
            Already registered?{' '}
            <Link to="/login" className="font-semibold text-indigo-600 hover:text-indigo-700">
              Sign in
            </Link>
          </p>
        </div>

        <p className="mt-6 text-center text-xs text-slate-400">
          By creating an account, you establish a new firm workspace as its owner.
        </p>
      </div>
    </div>
  )
}
