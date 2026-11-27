import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import AppLayout from './layouts/AppLayout'
import BudgetPage from './pages/BudgetPage'
import InsightsPage from './pages/InsightsPage'
import LifestylePage from './pages/LifestylePage'
import NotFoundPage from './pages/NotFoundPage'
import OverviewPage from './pages/OverviewPage'
import ShoppingPage from './pages/ShoppingPage'
import TransactionsPage from './pages/TransactionsPage'

function OverviewRedirect() {
  const { search } = useLocation()
  return <Navigate replace to={{ pathname: '/', search }} />
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<OverviewPage />} />
          <Route path="/overview" element={<OverviewRedirect />} />
          <Route path="/transactions" element={<TransactionsPage />} />
          <Route path="/lifestyle" element={<LifestylePage />} />
          <Route path="/shopping" element={<ShoppingPage />} />
          <Route path="/budget" element={<BudgetPage />} />
          <Route path="/insights" element={<InsightsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
