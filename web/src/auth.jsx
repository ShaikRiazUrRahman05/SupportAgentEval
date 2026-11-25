import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Navigate, useLocation } from "react-router";
import { api } from "./api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined); // undefined = still checking, null = signed out

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  const value = {
    user,
    login: useCallback(async (email, password) => setUser(await api.login(email, password)), []),
    signup: useCallback(async (name, email, password) => setUser(await api.signup(name, email, password)), []),
    demo: useCallback(async () => setUser(await api.demo()), []),
    logout: useCallback(async () => {
      await api.logout().catch(() => {});
      setUser(null);
    }, []),
  };
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);

export function RequireAuth({ children }) {
  const { user } = useAuth();
  const location = useLocation();
  if (user === undefined) return <p className="p-8 text-slate">Loading…</p>;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}
