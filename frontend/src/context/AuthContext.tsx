import React, { createContext, useContext, useEffect, useState } from 'react'
import { api, clearTokens, getAccessToken, setTokens } from '../lib/api'
import type { User } from '../types/api'

interface AuthContextValue {
  user: User | null
  loading: boolean
  canOperate: boolean
  isAdmin: boolean
  login: (usernameOrEmail: string, password: string) => Promise<void>
  register: (email: string, username: string, password: string) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const token = getAccessToken()
    if (!token) {
      setLoading(false)
      return
    }
    api
      .me()
      .then(setUser)
      .catch(() => {
        clearTokens()
        setUser(null)
      })
      .finally(() => setLoading(false))
  }, [])

  const login = async (usernameOrEmail: string, password: string) => {
    const tokens = await api.login(usernameOrEmail, password)
    setTokens(tokens.access_token, tokens.refresh_token)
    const me = await api.me()
    setUser(me)
  }

  const register = async (email: string, username: string, password: string) => {
    await api.register(email, username, password)
    await login(username, password)
  }

  const logout = () => {
    clearTokens()
    setUser(null)
  }

  const canOperate = user?.role === 'admin' || user?.role === 'operator'
  const isAdmin = user?.role === 'admin'

  return (
    <AuthContext.Provider value={{ user, loading, canOperate, isAdmin, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
