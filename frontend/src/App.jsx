import { useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { onAuthStateChanged, signOut } from 'firebase/auth'
import { auth } from './firebase'
import Login from './login/login'
import Prometheus from './prometheus/Prometheus'
import WorkspaceLayout from './workspace/WorkspaceLayout'
import SquadBoard from './workspace/SquadBoard'
import PitchReport from './workspace/PitchReport'
import ReportPage from './workspace/ReportPage'

function App() {
  const [user, setUser] = useState(null)
  const [authChecked, setAuthChecked] = useState(false)

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, (firebaseUser) => {
      setUser(firebaseUser)
      setAuthChecked(true)
    })
    return unsubscribe
  }, [])

  if (!authChecked) {
    return <div className="auth-loading" />
  }

  if (!user) {
    return <Login />
  }

  const handleLogout = () => signOut(auth)

  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/prometheus" replace />} />
        <Route path="/prometheus" element={<Prometheus user={user} onLogout={handleLogout} />} />
        <Route path="/workspace" element={<WorkspaceLayout user={user} onLogout={handleLogout} />}>
          <Route index element={<SquadBoard />} />
          <Route path="pitch-report" element={<PitchReport />} />
          <Route path="report" element={<ReportPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App
