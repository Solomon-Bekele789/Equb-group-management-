import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bell,
  BookOpen,
  Calendar,
  CheckCircle2,
  CheckSquare,
  CreditCard,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  Megaphone,
  Menu,
  Moon,
  Receipt,
  Scale,
  Search,
  Settings,
  Shield,
  Sun,
  User,
  Users,
  Vote,
  Wallet,
  X,
} from 'lucide-react'

import { apiClient } from '@/api/client'
import { OfflineBanner } from './PageState'
import { ReauthDialog } from './ReauthDialog'
import { Button } from './ui'
import { useAuth, type GroupRole } from '@/contexts/AuthContext'

interface NavItem {
  to: string
  labelKey: string
  icon: ReactNode
  roles?: GroupRole[]
}

const OFFICER_ROLES: GroupRole[] = ['owner', 'treasurer', 'secretary', 'auditor']

export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const {
    user,
    groups,
    activeGroup,
    activeGroupId,
    setActiveGroupId,
    language,
    setLanguage,
    calendar,
    setCalendar,
    theme,
    setTheme,
    signOut,
  } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')
  const [bellOpen, setBellOpen] = useState(false)
  const [offline, setOffline] = useState(() =>
    typeof navigator !== 'undefined' ? !navigator.onLine : false,
  )
  const qc = useQueryClient()

  const unreadQuery = useQuery({
    queryKey: ['unread-count'],
    enabled: Boolean(user),
    queryFn: () =>
      apiClient.get<{ unread_count: number }>('/api/v1/notifications/unread-count'),
    refetchInterval: 60_000,
  })

  const recentNotifsQuery = useQuery({
    queryKey: ['notifications-preview'],
    enabled: bellOpen && Boolean(user),
    queryFn: () =>
      apiClient.get<{ items: Array<{ id: string; type: string; read_at: string | null }> }>(
        '/api/v1/notifications',
        { query: { limit: 5, unread_only: true } },
      ),
  })

  useEffect(() => {
    const onOnline = () => setOffline(false)
    const onOffline = () => setOffline(true)
    window.addEventListener('online', onOnline)
    window.addEventListener('offline', onOffline)
    return () => {
      window.removeEventListener('online', onOnline)
      window.removeEventListener('offline', onOffline)
    }
  }, [])

  const navItems: NavItem[] = [
    { to: '/dashboard', labelKey: 'nav.dashboard', icon: <LayoutDashboard className="h-4 w-4" /> },
    { to: '/groups', labelKey: 'nav.groups', icon: <Users className="h-4 w-4" /> },
    { to: '/members', labelKey: 'nav.members', icon: <Users className="h-4 w-4" /> },
    { to: '/rounds', labelKey: 'nav.rounds', icon: <Calendar className="h-4 w-4" /> },
    { to: '/schedule', labelKey: 'nav.schedule', icon: <Calendar className="h-4 w-4" /> },
    { to: '/payments', labelKey: 'nav.payments', icon: <CreditCard className="h-4 w-4" /> },
    { to: '/payouts', labelKey: 'nav.payouts', icon: <Wallet className="h-4 w-4" /> },
    { to: '/approvals', labelKey: 'nav.approvals', icon: <CheckSquare className="h-4 w-4" /> },
    { to: '/penalties', labelKey: 'nav.penalties', icon: <Scale className="h-4 w-4" /> },
    { to: '/documents', labelKey: 'nav.documents', icon: <FileText className="h-4 w-4" /> },
    {
      to: '/ledger',
      labelKey: 'nav.ledger',
      icon: <BookOpen className="h-4 w-4" />,
      roles: OFFICER_ROLES,
    },
    {
      to: '/expenses',
      labelKey: 'nav.expenses',
      icon: <Receipt className="h-4 w-4" />,
      roles: OFFICER_ROLES,
    },
    {
      to: '/reconciliations',
      labelKey: 'nav.reconciliations',
      icon: <CheckCircle2 className="h-4 w-4" />,
      roles: OFFICER_ROLES,
    },
    { to: '/reports', labelKey: 'nav.reports', icon: <BarChart3 className="h-4 w-4" /> },
    { to: '/announcements', labelKey: 'nav.announcements', icon: <Megaphone className="h-4 w-4" /> },
    { to: '/meetings', labelKey: 'nav.meetings', icon: <Calendar className="h-4 w-4" /> },
    { to: '/polls', labelKey: 'nav.polls', icon: <Vote className="h-4 w-4" /> },
    { to: '/notifications', labelKey: 'nav.notifications', icon: <Bell className="h-4 w-4" /> },
    { to: '/search', labelKey: 'nav.search', icon: <Search className="h-4 w-4" /> },
    {
      to: '/audit-logs',
      labelKey: 'nav.auditLogs',
      icon: <History className="h-4 w-4" />,
      roles: OFFICER_ROLES,
    },
    {
      to: '/settings',
      labelKey: 'nav.settings',
      icon: <Settings className="h-4 w-4" />,
      roles: ['owner', 'treasurer', 'secretary'],
    },
    {
      to: '/closure',
      labelKey: 'nav.closure',
      icon: <CheckSquare className="h-4 w-4" />,
      roles: ['owner'],
    },
    { to: '/profile', labelKey: 'nav.profile', icon: <User className="h-4 w-4" /> },
    ...(user?.is_platform_admin
      ? [{ to: '/admin', labelKey: 'nav.admin', icon: <Shield className="h-4 w-4" /> }]
      : []),
  ]

  const visibleNav = navItems.filter(
    (item) => !item.roles || (activeGroup && item.roles.includes(activeGroup.role)),
  )

  const handleSignOut = async () => {
    await signOut()
    navigate('/login')
  }

  return (
    <div className="min-h-screen flex flex-col">
      <OfflineBanner offline={offline} />
      <ReauthDialog />

      <header
        className="sticky top-0 z-30 border-b px-4 py-3"
        style={{
          backgroundColor: 'var(--color-surface)',
          borderColor: 'var(--color-border)',
        }}
      >
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              className="rounded p-1.5 md:hidden"
              onClick={() => setMenuOpen((v) => !v)}
              aria-label="Toggle navigation"
            >
              {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <Link to="/dashboard" className="text-lg font-bold" style={{ color: 'var(--color-primary)' }}>
              {t('app.name')}
            </Link>
            {groups.length > 0 && (
              <select
                aria-label="Active Equb group"
                value={activeGroupId ?? ''}
                onChange={(e) => setActiveGroupId(e.target.value || null)}
                className="max-w-[200px] rounded-[var(--radius-control)] border px-2 py-1 text-xs font-medium"
                style={{ backgroundColor: 'var(--color-surface-alt)' }}
              >
                {groups.map((g) => (
                  <option key={g.group_id} value={g.group_id}>
                    {g.group_name} ({g.role})
                  </option>
                ))}
              </select>
            )}
          </div>

          <div className="flex items-center gap-2">
            {activeGroupId && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  if (searchTerm.trim().length >= 2) {
                    navigate(`/search?q=${encodeURIComponent(searchTerm.trim())}`)
                  }
                }}
                className="hidden sm:flex items-center"
              >
                <input
                  type="search"
                  aria-label={t('nav.search')}
                  placeholder={`${t('nav.search')}...`}
                  value={searchTerm}
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="w-36 rounded-[var(--radius-control)] border px-2 py-1 text-xs"
                  style={{ backgroundColor: 'var(--color-surface-alt)' }}
                />
              </form>
            )}
            <div className="relative">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setBellOpen((v) => !v)}
                aria-label={t('nav.notifications')}
              >
                <Bell className="h-3.5 w-3.5" />
                {(unreadQuery.data?.unread_count ?? 0) > 0 && (
                  <span className="ml-1 rounded-full bg-red-600 px-1.5 text-[10px] font-bold text-white">
                    {unreadQuery.data?.unread_count}
                  </span>
                )}
              </Button>
              {bellOpen && (
                <div
                  className="absolute right-0 mt-2 w-64 rounded-[var(--radius-card)] border p-3 shadow-lg z-40"
                  style={{ backgroundColor: 'var(--color-surface)', borderColor: 'var(--color-border)' }}
                >
                  <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                    <span>{t('nav.notifications')}</span>
                    <button
                      type="button"
                      className="underline"
                      onClick={() => {
                        void apiClient.post('/api/v1/notifications/read-all', {}).then(() => {
                          void qc.invalidateQueries({ queryKey: ['unread-count'] })
                          void qc.invalidateQueries({ queryKey: ['notifications-preview'] })
                        })
                      }}
                    >
                      {t('notifications.markAllRead')}
                    </button>
                  </div>
                  <div className="space-y-1.5 text-xs">
                    {(recentNotifsQuery.data?.items ?? []).length === 0 ? (
                      <p style={{ color: 'var(--color-text-muted)' }}>No unread alerts.</p>
                    ) : (
                      (recentNotifsQuery.data?.items ?? []).map((n) => (
                        <div key={n.id} className="truncate">
                          {n.type}
                        </div>
                      ))
                    )}
                  </div>
                  <Link
                    to="/notifications"
                    onClick={() => setBellOpen(false)}
                    className="mt-2 block text-xs underline"
                  >
                    View all
                  </Link>
                </div>
              )}
            </div>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setLanguage(language === 'en' ? 'am' : 'en')}
              aria-label="Toggle language"
            >
              {language === 'en' ? 'አማ' : 'EN'}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setCalendar(calendar === 'gregorian' ? 'ethiopian' : 'gregorian')}
              aria-label="Toggle calendar"
            >
              {calendar === 'gregorian' ? 'GC' : 'EC'}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label="Toggle theme"
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </Button>
            <span className="hidden text-xs font-medium sm:inline" style={{ color: 'var(--color-text-muted)' }}>
              {user?.display_name}
            </span>
            <Button variant="ghost" size="sm" onClick={() => void handleSignOut()} aria-label={t('auth.logout')}>
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-7xl flex-1 gap-6 px-4 py-6">
        <aside
          className={`${
            menuOpen ? 'block' : 'hidden'
          } w-56 shrink-0 space-y-1 md:block`}
        >
          <nav aria-label="Main navigation" className="space-y-1">
            {visibleNav.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                onClick={() => setMenuOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-[var(--radius-control)] px-3 py-2 text-sm font-medium transition-colors ${
                    isActive ? 'font-semibold' : ''
                  }`
                }
                style={({ isActive }) =>
                  isActive
                    ? {
                        backgroundColor: 'var(--color-primary-container)',
                        color: 'var(--color-primary)',
                      }
                    : { color: 'var(--color-text-muted)' }
                }
              >
                {item.icon}
                <span>{t(item.labelKey)}</span>
              </NavLink>
            ))}
          </nav>
        </aside>

        <main className="min-w-0 flex-1 space-y-6">{children}</main>
      </div>
    </div>
  )
}
