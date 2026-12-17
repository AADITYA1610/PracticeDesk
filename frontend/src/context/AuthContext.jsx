
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from 'react'
import api from '../services/api'

const AuthContext = createContext(null)

const TOKEN_KEY = 'practice_desk_token'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const clearSession = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY)
    setUser(null)
  }, [])

  const fetchCurrentUser = useCallback(async () => {
    const response = await api.get('/auth/me')
    setUser(response.data)
    return response.data
  }, [])

  const login = async (email, password) => {
    const response = await api.post('/auth/login', {
      email,
      password,
    })

    localStorage.setItem(TOKEN_KEY, response.data.access_token)

    try {
      return await fetchCurrentUser()
    } catch (error) {
      clearSession()
      throw error
    }
  }

  const register = async (details) => {
    const response = await api.post('/auth/register', details)

    localStorage.setItem(TOKEN_KEY, response.data.access_token)

    try {
      return await fetchCurrentUser()
    } catch (error) {
      clearSession()
      throw error
    }
  }

  const logout = () => {
    clearSession()
  }

  useEffect(() => {
    const restoreSession = async () => {
      const token = localStorage.getItem(TOKEN_KEY)

      if (!token) {
        setLoading(false)
        return
      }

      try {
        await fetchCurrentUser()
      } catch {
        clearSession()
      } finally {
        setLoading(false)
      }
    }

    restoreSession()
  }, [fetchCurrentUser, clearSession])

  return (
    <AuthContext.Provider
      value={{ user, loading, login, register, logout }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)

  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider')
  }

  return context
}
