import { Link, useLocation } from 'react-router-dom'
import { periodSearch } from '../utils/period'

export default function WorkspaceLink({ to, ...props }) {
  const { pathname, search } = useLocation()
  return <Link to={{ pathname: to, search: pathname === to ? search : periodSearch(search) }} {...props} />
}
