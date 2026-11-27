import { useCallback } from 'react'
import { useOutletContext } from 'react-router-dom'
import useApiRequest from './useApiRequest'

export default function useExpenseQuery(load, params) {
  const { expenseRevision } = useOutletContext()
  const query = new URLSearchParams(params).toString()
  const request = useCallback((signal) => load(new URLSearchParams(query), signal), [load, query])
  return useApiRequest(request, expenseRevision)
}
