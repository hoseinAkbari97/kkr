import { createRoot } from 'react-dom/client'
import { BrowserRouter as Router, Route, Routes, useLocation } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { BottomNav } from './components/BottomNav'

import { DrillSolver } from './features/drills/DrillSolver'
import { ReviewQueue } from './features/review/ReviewQueue'
import { MistakeVault } from './features/vault/MistakeVault'

createRoot(document.getElementById('root') as HTMLElement).render(
  <Router>
    <AuthProvider>
      <Routes>
        <Route path="/" element={<BottomNav />} />
        <Route path="/drills" element={<DrillSolver />} />
        <Route path="/drills/:drillId" element={<DrillSolver />} />
        <Route path="/review" element={<ReviewQueue />} />
        <Route path="/vault" element={<MistakeVault />} />
      </Routes>
    </AuthProvider>
  </Router>
)
