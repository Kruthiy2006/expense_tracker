import { Fragment } from 'react'
import Skeleton from './Skeleton'

export default function DataTable({ caption, columns, rows, getRowKey, loading = false, emptyState, renderDetails }) {
  return (
    <div className="overflow-x-auto" role="region" aria-label={caption} tabIndex={0}>
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{caption}</caption>
        <thead className="border-y border-line bg-canvas text-muted">
          <tr>
            {columns.map((column) => (
              <th key={column.key} scope="col" className={`px-4 py-3 font-medium ${column.className ?? ''}`}>
                {column.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-line" aria-busy={loading}>
          {loading && (
            <tr><td colSpan={columns.length} className="p-5">
              <span className="sr-only" role="status">Loading {caption}</span>
              <Skeleton className="mb-3 w-2/3" />
              <Skeleton className="w-1/2" />
            </td></tr>
          )}
          {!loading && rows.length === 0 && <tr><td colSpan={columns.length}>{emptyState}</td></tr>}
          {!loading && rows.map((row) => {
            const details = renderDetails?.(row)
            return (
              <Fragment key={getRowKey(row)}>
                <tr>
                  {columns.map((column) => (
                    <td key={column.key} className={`px-4 py-3 ${column.className ?? ''}`}>
                      {column.render ? column.render(row) : row[column.key]}
                    </td>
                  ))}
                </tr>
                {details && <tr><td colSpan={columns.length} className="bg-canvas p-4">{details}</td></tr>}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
