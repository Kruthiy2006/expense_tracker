import { Activity, LayoutGrid, ReceiptText, ShoppingBasket, Sparkles, Wallet } from 'lucide-react'

export const navigation = [
  { path: '/', title: 'Overview', icon: LayoutGrid, month: true },
  { path: '/transactions', title: 'Transactions', icon: ReceiptText, month: true },
  { path: '/lifestyle', title: 'Lifestyle Intelligence', icon: Activity, month: true },
  { path: '/shopping', title: 'Smart Shopping', icon: ShoppingBasket },
  { path: '/budget', title: 'Budget Planner', icon: Wallet, month: true },
  { path: '/insights', title: 'AI Insights', icon: Sparkles },
]
