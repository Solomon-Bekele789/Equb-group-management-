import { type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { EmptyState, ErrorState, LoadingState } from './PageState'
import { Button } from './ui'

export interface ColumnDef<T> {
  key: string
  header: string
  align?: 'left' | 'right'
  render: (row: T) => ReactNode
}

export function DataTable<T>({
  rows,
  columns,
  rowKey,
  isLoading,
  error,
  onRetry,
  emptyTitle,
  hasMore,
  onLoadMore,
  isFetchingMore,
  onRowClick,
}: {
  rows: T[]
  columns: ColumnDef<T>[]
  rowKey: (row: T) => string
  isLoading?: boolean
  error?: string | null
  onRetry?: () => void
  emptyTitle?: string
  hasMore?: boolean
  onLoadMore?: () => void
  isFetchingMore?: boolean
  onRowClick?: (row: T) => void
}) {
  const { t } = useTranslation()

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState message={error} onRetry={onRetry} />
  if (!rows.length) return <EmptyState title={emptyTitle} />

  return (
    <div className="space-y-3">
      {/* Desktop table */}
      <div
        className="hidden overflow-x-auto rounded-[var(--radius-card)] border md:block"
        style={{
          backgroundColor: 'var(--color-surface)',
          borderColor: 'var(--color-border)',
        }}
      >
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr style={{ backgroundColor: 'var(--color-surface-alt)' }}>
              {columns.map((col) => (
                <th
                  key={col.key}
                  scope="col"
                  className={`border-b px-4 py-3 font-semibold ${
                    col.align === 'right' ? 'text-right' : 'text-left'
                  }`}
                  style={{ color: 'var(--color-text-muted)' }}
                >
                  {col.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={rowKey(row)}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={onRowClick ? 'cursor-pointer hover:opacity-90' : undefined}
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`border-b px-4 py-3 ${
                      col.align === 'right' ? 'text-right' : 'text-left'
                    }`}
                  >
                    {col.render(row)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Mobile card list */}
      <div className="space-y-2 md:hidden">
        {rows.map((row) => (
          <div
            key={rowKey(row)}
            onClick={onRowClick ? () => onRowClick(row) : undefined}
            className={`space-y-2 rounded-[var(--radius-card)] border p-4 text-sm ${
              onRowClick ? 'cursor-pointer' : ''
            }`}
            style={{
              backgroundColor: 'var(--color-surface)',
              borderColor: 'var(--color-border)',
            }}
          >
            {columns.map((col) => (
              <div key={col.key} className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium" style={{ color: 'var(--color-text-muted)' }}>
                  {col.header}
                </span>
                <div>{col.render(row)}</div>
              </div>
            ))}
          </div>
        ))}
      </div>

      {hasMore && onLoadMore && (
        <div className="flex justify-center pt-2">
          <Button variant="secondary" onClick={onLoadMore} disabled={isFetchingMore}>
            {isFetchingMore ? t('common.states.loading') : t('common.actions.loadMore')}
          </Button>
        </div>
      )}
    </div>
  )
}
