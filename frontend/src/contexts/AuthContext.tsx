import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { useTranslation } from 'react-i18next'

import { apiClient, configureApiAuth } from '@/api/client'
import type { CalendarPreference } from '@/lib/calendar'
import { isSupabaseConfigured, supabase } from '@/lib/supabase'

export type GroupRole = 'owner' | 'treasurer' | 'secretary' | 'auditor' | 'member'
export type ThemePreference = 'light' | 'dark' | 'system'

export interface UserProfile {
  id: string
  display_name: string
  email: string | null
  phone: string | null
  phone_verified: boolean
  language: 'en' | 'am'
  calendar: CalendarPreference
  avatar_url: string | null
  is_platform_admin: boolean
  created_at: string
}

export interface UserGroupSummary {
  group_id: string
  group_no: string
  group_name: string
  role: GroupRole
  status: string
  member_no: number
  payout_position: number | null
}

interface AuthContextValue {
  isAuthenticated: boolean
  isLoading: boolean
  user: UserProfile | null
  groups: UserGroupSummary[]
  activeGroup: UserGroupSummary | null
  activeGroupId: string | null
  setActiveGroupId: (groupId: string | null) => void
  calendar: CalendarPreference
  setCalendar: (cal: CalendarPreference) => void
  language: 'en' | 'am'
  setLanguage: (lang: 'en' | 'am') => void
  theme: ThemePreference
  setTheme: (theme: ThemePreference) => void
  signInWithPassword: (email: string, password: string) => Promise<void>
  signInWithToken: (token: string) => Promise<void>
  signOut: () => Promise<void>
  refreshMe: () => Promise<void>
  reauthOpen: boolean
  submitReauthPassword: (password: string) => Promise<string | null>
  cancelReauth: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)
const TOKEN_KEY = 'equb.access_token'
const ACTIVE_GROUP_KEY = 'equb.active_group_id'
const THEME_KEY = 'equb.theme'
const CAL_KEY = 'equb.calendar'

function applyThemeClass(theme: ThemePreference): void {
  const root = document.documentElement
  const prefersDark =
    typeof window !== 'undefined' &&
    window.matchMedia?.('(prefers-color-scheme: dark)').matches
  const isDark = theme === 'dark' || (theme === 'system' && prefersDark)
  root.classList.toggle('dark', isDark)
  root.setAttribute('data-theme', isDark ? 'dark' : 'light')
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const { i18n } = useTranslation()
  const [token, setToken] = useState<string | null>(() =>
    typeof window !== 'undefined' ? window.localStorage.getItem(TOKEN_KEY) : null,
  )
  const [user, setUser] = useState<UserProfile | null>(null)
  const [groups, setGroups] = useState<UserGroupSummary[]>([])
  const [activeGroupId, setActiveGroupIdState] = useState<string | null>(() =>
    typeof window !== 'undefined' ? window.localStorage.getItem(ACTIVE_GROUP_KEY) : null,
  )
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [language, setLanguageState] = useState<'en' | 'am'>(() =>
    i18n.language === 'am' ? 'am' : 'en',
  )
  const [calendar, setCalendarState] = useState<CalendarPreference>(() => {
    const stored = typeof window !== 'undefined' ? window.localStorage.getItem(CAL_KEY) : null
    return stored === 'ethiopian' ? 'ethiopian' : 'gregorian'
  })
  const [theme, setThemeState] = useState<ThemePreference>(() => {
    const stored = typeof window !== 'undefined' ? window.localStorage.getItem(THEME_KEY) : null
    return stored === 'dark' || stored === 'light' || stored === 'system' ? stored : 'system'
  })

  const [reauthOpen, setReauthOpen] = useState(false)
  const reauthResolverRef = useRef<((ok: boolean) => void) | null>(null)
  const tokenRef = useRef<string | null>(token)
  const langRef = useRef<'en' | 'am'>(language)

  useEffect(() => {
    tokenRef.current = token
  }, [token])

  useEffect(() => {
    langRef.current = language
  }, [language])

  useEffect(() => {
    applyThemeClass(theme)
  }, [theme])

  const setActiveGroupId = useCallback((groupId: string | null) => {
    setActiveGroupIdState(groupId)
    if (typeof window !== 'undefined') {
      if (groupId) window.localStorage.setItem(ACTIVE_GROUP_KEY, groupId)
      else window.localStorage.removeItem(ACTIVE_GROUP_KEY)
    }
  }, [])

  const setLanguage = useCallback(
    (lang: 'en' | 'am') => {
      setLanguageState(lang)
      void i18n.changeLanguage(lang)
      if (typeof window !== 'undefined') {
        window.localStorage.setItem('equb.lang', lang)
      }
    },
    [i18n],
  )

  const setCalendar = useCallback((cal: CalendarPreference) => {
    setCalendarState(cal)
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(CAL_KEY, cal)
    }
  }, [])

  const setTheme = useCallback((next: ThemePreference) => {
    setThemeState(next)
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(THEME_KEY, next)
    }
  }, [])

  const promptReauth = useCallback((): Promise<boolean> => {
    setReauthOpen(true)
    return new Promise((resolve) => {
      reauthResolverRef.current = resolve
    })
  }, [])

  const refreshAccessToken = useCallback(async (): Promise<string | null> => {
    if (!supabase) return null
    const { data, error } = await supabase.auth.refreshSession()
    if (error || !data.session?.access_token) return null
    const fresh = data.session.access_token
    tokenRef.current = fresh
    setToken(fresh)
    window.localStorage.setItem(TOKEN_KEY, fresh)
    return fresh
  }, [])

  useEffect(() => {
    configureApiAuth({
      getAccessToken: () => tokenRef.current,
      getLanguage: () => langRef.current,
      refreshToken: refreshAccessToken,
      promptReauth,
    })
  }, [promptReauth, refreshAccessToken])

  const loadMe = useCallback(async () => {
    if (!tokenRef.current) {
      setUser(null)
      setGroups([])
      setIsLoading(false)
      return
    }
    setIsLoading(true)
    try {
      const [me, myGroups] = await Promise.all([
        apiClient.get<UserProfile>('/api/v1/me'),
        apiClient.get<UserGroupSummary[]>('/api/v1/me/groups'),
      ])
      setUser(me)
      setGroups(myGroups)
      setLanguage(me.language)
      setCalendar(me.calendar)
      setActiveGroupIdState((prev) => {
        if (prev && myGroups.some((g) => g.group_id === prev)) return prev
        const first = myGroups[0]?.group_id ?? null
        if (first) window.localStorage.setItem(ACTIVE_GROUP_KEY, first)
        return first
      })
    } catch {
      setUser(null)
      setGroups([])
    } finally {
      setIsLoading(false)
    }
  }, [setCalendar, setLanguage])

  useEffect(() => {
    let active = true
    async function init() {
      if (isSupabaseConfigured && supabase) {
        const { data } = await supabase.auth.getSession()
        if (active && data.session?.access_token) {
          tokenRef.current = data.session.access_token
          setToken(data.session.access_token)
          window.localStorage.setItem(TOKEN_KEY, data.session.access_token)
        }
      }
      if (active) {
        await loadMe()
      }
    }
    void init()
    return () => {
      active = false
    }
  }, [loadMe])

  const signInWithPassword = useCallback(
    async (email: string, password: string) => {
      if (!supabase) {
        throw new Error('Supabase Auth is not configured in environment variables.')
      }
      const { data, error } = await supabase.auth.signInWithPassword({ email, password })
      if (error || !data.session?.access_token) {
        throw new Error(error?.message ?? 'Invalid login credentials.')
      }
      tokenRef.current = data.session.access_token
      setToken(data.session.access_token)
      window.localStorage.setItem(TOKEN_KEY, data.session.access_token)
      await loadMe()
    },
    [loadMe],
  )

  const signInWithToken = useCallback(
    async (nextToken: string) => {
      tokenRef.current = nextToken
      setToken(nextToken)
      window.localStorage.setItem(TOKEN_KEY, nextToken)
      await loadMe()
    },
    [loadMe],
  )

  const signOut = useCallback(async () => {
    if (supabase) {
      await supabase.auth.signOut()
    }
    tokenRef.current = null
    setToken(null)
    setUser(null)
    setGroups([])
    window.localStorage.removeItem(TOKEN_KEY)
    window.localStorage.removeItem(ACTIVE_GROUP_KEY)
  }, [])

  const submitReauthPassword = useCallback(
    async (password: string): Promise<string | null> => {
      if (!supabase || !user?.email) {
        reauthResolverRef.current?.(false)
        reauthResolverRef.current = null
        setReauthOpen(false)
        return 'Password re-authentication requires configured email session.'
      }
      const { data, error } = await supabase.auth.signInWithPassword({
        email: user.email,
        password,
      })
      if (error || !data.session?.access_token) {
        return error?.message ?? 'Incorrect password.'
      }
      tokenRef.current = data.session.access_token
      setToken(data.session.access_token)
      window.localStorage.setItem(TOKEN_KEY, data.session.access_token)
      setReauthOpen(false)
      reauthResolverRef.current?.(true)
      reauthResolverRef.current = null
      return null
    },
    [user?.email],
  )

  const cancelReauth = useCallback(() => {
    setReauthOpen(false)
    reauthResolverRef.current?.(false)
    reauthResolverRef.current = null
  }, [])

  const activeGroup = groups.find((g) => g.group_id === activeGroupId) ?? null

  return (
    <AuthContext.Provider
      value={{
        isAuthenticated: Boolean(token && user),
        isLoading,
        user,
        groups,
        activeGroup,
        activeGroupId,
        setActiveGroupId,
        calendar,
        setCalendar,
        language,
        setLanguage,
        theme,
        setTheme,
        signInWithPassword,
        signInWithToken,
        signOut,
        refreshMe: loadMe,
        reauthOpen,
        submitReauthPassword,
        cancelReauth,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
