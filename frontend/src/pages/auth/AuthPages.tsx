import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'

import { Button, Card, FormField, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { isSupabaseConfigured, supabase } from '@/lib/supabase'

export function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { signInWithPassword, signInWithToken } = useAuth()
  const { pushToast } = useToast()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [devToken, setDevToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handlePasswordSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      await signInWithPassword(email, password)
      pushToast(t('auth.login.title'), 'success')
      navigate('/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('common.states.error'))
    } finally {
      setBusy(false)
    }
  }

  const handleTokenSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!devToken.trim()) return
    setError(null)
    setBusy(true)
    try {
      await signInWithToken(devToken.trim())
      navigate('/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : t('common.states.error'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card title={t('auth.login.title')}>
        {error && (
          <p role="alert" className="mb-3 rounded border p-2.5 text-sm" style={{ borderColor: 'var(--color-danger)', color: 'var(--color-danger)' }}>
            {error}
          </p>
        )}

        {isSupabaseConfigured ? (
          <form onSubmit={(e) => void handlePasswordSubmit(e)} className="space-y-4">
            <FormField label={t('auth.login.email')} htmlFor="login-email">
              <TextInput
                id="login-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </FormField>
            <FormField label={t('auth.login.password')} htmlFor="login-password">
              <TextInput
                id="login-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </FormField>
            <Button type="submit" className="w-full" disabled={busy}>
              {t('auth.login.submit')}
            </Button>
          </form>
        ) : (
          <form onSubmit={(e) => void handleTokenSubmit(e)} className="space-y-4">
            <FormField
              label="Access JWT (Local Dev / Test Mode)"
              htmlFor="dev-token"
              hint="Supabase Auth env vars are unset locally; paste a bearer JWT to sign in."
            >
              <TextInput
                id="dev-token"
                value={devToken}
                onChange={(e) => setDevToken(e.target.value)}
                placeholder="eyJ..."
                required
              />
            </FormField>
            <Button type="submit" className="w-full" disabled={busy}>
              {t('auth.login.submit')}
            </Button>
          </form>
        )}

        <div className="mt-4 flex justify-between text-xs" style={{ color: 'var(--color-primary)' }}>
          <Link to="/register">{t('auth.register.title')}</Link>
          <Link to="/forgot-password">{t('auth.login.forgotPassword')}</Link>
        </div>
      </Card>
    </div>
  )
}

export function RegisterPage() {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const navigate = useNavigate()
  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!supabase) {
      setError('Supabase Auth is not configured.')
      return
    }
    setBusy(true)
    setError(null)
    const { error: sbErr } = await supabase.auth.signUp({
      email,
      password,
      options: { data: { display_name: displayName } },
    })
    setBusy(false)
    if (sbErr) {
      setError(sbErr.message)
      return
    }
    pushToast('Check your email to confirm your account.', 'success')
    navigate('/login')
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card title={t('auth.register.title')}>
        {error && (
          <p role="alert" className="mb-3 text-sm" style={{ color: 'var(--color-danger)' }}>
            {error}
          </p>
        )}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <FormField label={t('auth.register.displayName')} htmlFor="reg-name">
            <TextInput
              id="reg-name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              required
            />
          </FormField>
          <FormField label={t('auth.login.email')} htmlFor="reg-email">
            <TextInput
              id="reg-email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </FormField>
          <FormField label={t('auth.login.password')} htmlFor="reg-password">
            <TextInput
              id="reg-password"
              type="password"
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </FormField>
          <Button type="submit" className="w-full" disabled={busy}>
            {t('auth.register.submit')}
          </Button>
        </form>
        <div className="mt-4 text-xs" style={{ color: 'var(--color-primary)' }}>
          <Link to="/login">{t('auth.login.title')}</Link>
        </div>
      </Card>
    </div>
  )
}

export function ForgotPasswordPage() {
  const { t } = useTranslation()
  const { pushToast } = useToast()
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (supabase) {
      await supabase.auth.resetPasswordForEmail(email, {
        redirectTo: `${window.location.origin}/reset-password`,
      })
    }
    setSent(true)
    pushToast('If an account exists, a reset link has been sent.', 'info')
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card title={t('auth.forgotPassword.title')}>
        {sent ? (
          <p className="text-sm">Check your inbox for password recovery instructions.</p>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
            <FormField label={t('auth.login.email')} htmlFor="fp-email">
              <TextInput
                id="fp-email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </FormField>
            <Button type="submit" className="w-full">
              {t('common.actions.submit')}
            </Button>
          </form>
        )}
        <div className="mt-4 text-xs" style={{ color: 'var(--color-primary)' }}>
          <Link to="/login">{t('common.actions.back')}</Link>
        </div>
      </Card>
    </div>
  )
}

export function ResetPasswordPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { pushToast } = useToast()
  const [password, setPassword] = useState('')
  const [err, setErr] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!supabase) return
    const { error } = await supabase.auth.updateUser({ password })
    if (error) {
      setErr(error.message)
      return
    }
    pushToast('Password updated.', 'success')
    navigate('/login')
  }

  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-12">
      <Card title={t('auth.resetPassword.title')}>
        {err && (
          <p role="alert" className="mb-3 text-sm" style={{ color: 'var(--color-danger)' }}>
            {err}
          </p>
        )}
        <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
          <FormField label={t('auth.login.password')} htmlFor="rp-pass">
            <TextInput
              id="rp-pass"
              type="password"
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </FormField>
          <Button type="submit" className="w-full">
            {t('common.actions.save')}
          </Button>
        </form>
      </Card>
    </div>
  )
}

export function VerifyPhonePage() {
  const { t } = useTranslation()
  const { refreshMe } = useAuth()
  const { pushToast } = useToast()
  const [phone, setPhone] = useState('+251')
  const [otp, setOtp] = useState('')
  const [step, setStep] = useState<'phone' | 'otp'>('phone')
  const [err, setErr] = useState<string | null>(null)

  const sendOtp = async (e: FormEvent) => {
    e.preventDefault()
    if (!supabase) {
      setErr('Supabase Auth is not configured.')
      return
    }
    const { error } = await supabase.auth.updateUser({ phone })
    if (error) {
      setErr(error.message)
      return
    }
    setErr(null)
    setStep('otp')
  }

  const verifyOtp = async (e: FormEvent) => {
    e.preventDefault()
    if (!supabase) return
    const { error } = await supabase.auth.verifyOtp({
      phone,
      token: otp,
      type: 'phone_change',
    })
    if (error) {
      setErr(error.message)
      return
    }
    await refreshMe()
    pushToast('Phone number verified.', 'success')
  }

  return (
    <Card title={t('auth.verifyPhone.title')}>
      {err && (
        <p role="alert" className="mb-3 text-sm" style={{ color: 'var(--color-danger)' }}>
          {err}
        </p>
      )}
      {step === 'phone' ? (
        <form onSubmit={(e) => void sendOtp(e)} className="max-w-sm space-y-4">
          <FormField label={t('auth.register.phone')} htmlFor="vp-phone">
            <TextInput
              id="vp-phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              placeholder="+251911223344"
              required
            />
          </FormField>
          <Button type="submit">{t('common.actions.submit')}</Button>
        </form>
      ) : (
        <form onSubmit={(e) => void verifyOtp(e)} className="max-w-sm space-y-4">
          <FormField label="Verification code" htmlFor="vp-otp">
            <TextInput
              id="vp-otp"
              value={otp}
              onChange={(e) => setOtp(e.target.value)}
              required
            />
          </FormField>
          <Button type="submit">{t('common.actions.confirm')}</Button>
        </form>
      )}
    </Card>
  )
}
