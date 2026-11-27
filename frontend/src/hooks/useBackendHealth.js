import { fetchHealth } from '../services/api'
import useApiRequest from './useApiRequest'

export default function useBackendHealth() {
  const { error, isLoading, retry } = useApiRequest(fetchHealth)
  const status = isLoading ? 'checking' : error ? 'disconnected' : 'connected'
  return { status, error, retry }
}
