import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { apiClient } from '@/api/client'
import { DatePickerField } from '@/components/DatePickerField'
import { EmptyState, ErrorState, LoadingState } from '@/components/PageState'
import { Button, Card, FormField, SelectInput, TextInput } from '@/components/ui'
import { useAuth } from '@/contexts/AuthContext'
import { useToast } from '@/contexts/ToastContext'
import { extractApiErrorMessage } from '@/lib/errors'

type ReportKind =
  | 'collection'
  | 'outstanding'
  | 'payouts'
  | 'cashbook'
  | 'punctuality'
  | 'round'
  | 'settlement'
  | 'statement'

interface ReportPayload {
  report_type: string
  group_name: string
  currency: string
  columns: string[]
  rows: Array<Record<string, unknown>>
  summary: Record<string, string>
}

interface ReportJobStatus {
  id: string
  status: 'queued' | 'running' | 'completed' | 'failed'
  download_url: string | null
  error: string | null
}

export function ReportsPage() {
  const { activeGroupId, activeGroup } = useAuth()
  const { t } = useTranslation()
  const { pushToast } = useToast()

  const isOfficer = activeGroup && activeGroup.role !== 'member'
  const [kind, setKind] = useState<ReportKind>('collection')
  const [dateFrom, setDateFrom] = useState('2026-01-01')
  const [dateTo, setDateTo] = useState('2026-12-31')
  const [roundNo, setRoundNo] = useState(1)
  const [memberId, setMemberId] = useState('')
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [jobDownloadUrl, setJobDownloadUrl] = useState<string | null>(null)

  const membersQuery = useQuery({
    queryKey: ['report-members', activeGroupId],
    enabled: Boolean(activeGroupId),
    queryFn: () =>
      apiClient.get<{ items: Array<{ id: string; member_no: number; display_name: string }> }>(
        `/api/v1/groups/${activeGroupId}/members`,
        { query: { limit: 100 } },
      ),
  })

  const selectedMemberId = memberId || membersQuery.data?.items[0]?.id || ''

  const buildPath = (fmt: 'json' | 'pdf' | 'xlsx') => {
    if (kind === 'statement') {
      return {
        path: `/api/v1/members/${selectedMemberId}/statement`,
        query: { from: dateFrom, to: dateTo, format: fmt },
      }
    }
    if (kind === 'round') {
      return {
        path: `/api/v1/groups/${activeGroupId}/reports/round/${roundNo}`,
        query: { format: fmt },
      }
    }
    if (kind === 'cashbook') {
      return {
        path: `/api/v1/groups/${activeGroupId}/reports/cashbook`,
        query: { from: dateFrom, to: dateTo, format: fmt },
      }
    }
    return {
      path: `/api/v1/groups/${activeGroupId}/reports/${kind}`,
      query: { format: fmt },
    }
  }

  const reportQuery = useQuery({
    queryKey: ['report-view', activeGroupId, kind, dateFrom, dateTo, roundNo, selectedMemberId],
    enabled: Boolean(activeGroupId) && (kind !== 'statement' || Boolean(selectedMemberId)),
    queryFn: () => {
      const req = buildPath('json')
      return apiClient.get<ReportPayload>(req.path, { query: req.query })
    },
  })

  useEffect(() => {
    if (!activeJobId) return
    const timer = window.setInterval(() => {
      void apiClient
        .get<ReportJobStatus>(`/api/v1/report-jobs/${activeJobId}`)
        .then((job) => {
          if (job.status === 'completed') {
            setJobDownloadUrl(job.download_url)
            setActiveJobId(null)
            pushToast('Async report ready for download.', 'success')
          } else if (job.status === 'failed') {
            setActiveJobId(null)
            pushToast(job.error ?? 'Report job failed.', 'error')
          }
        })
        .catch(() => {
          setActiveJobId(null)
        })
    }, 2000)
    return () => window.clearInterval(timer)
  }, [activeJobId, pushToast])

  const handleExport = async (fmt: 'pdf' | 'xlsx') => {
    try {
      const req = buildPath(fmt)
      const blob = await apiClient.get<Blob>(req.path, {
        query: req.query,
        responseType: 'blob',
      })
      if (blob.type.includes('json')) {
        const job = JSON.parse(await blob.text()) as ReportJobStatus
        setActiveJobId(job.id)
        setJobDownloadUrl(null)
        pushToast('Large report queued; preparing download...', 'info')
        return
      }
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${kind}-report.${fmt}`
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      pushToast(extractApiErrorMessage(err, t), 'error')
    }
  }

  if (!activeGroupId) return <EmptyState title={t('groups.empty')} />

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t('nav.reports')}</h1>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" onClick={() => void handleExport('pdf')}>
            {t('reports.exportPdf')}
          </Button>
          <Button size="sm" variant="secondary" onClick={() => void handleExport('xlsx')}>
            {t('reports.exportXlsx')}
          </Button>
        </div>
      </div>

      {activeJobId && (
        <Card>
          <p className="text-sm">Generating large export job ({activeJobId.slice(0, 8)})...</p>
        </Card>
      )}

      {jobDownloadUrl && (
        <Card>
          <a href={jobDownloadUrl} target="_blank" rel="noreferrer" className="text-sm underline">
            Download generated report file
          </a>
        </Card>
      )}

      <Card>
        <div className="grid gap-3 sm:grid-cols-4 items-end">
          <FormField label="Report type">
            <SelectInput value={kind} onChange={(e) => setKind(e.target.value as ReportKind)}>
              <option value="collection">Collection</option>
              <option value="settlement">Settlement</option>
              <option value="statement">Member statement</option>
              {isOfficer && <option value="outstanding">Outstanding</option>}
              {isOfficer && <option value="payouts">Payout history</option>}
              {isOfficer && <option value="cashbook">Cashbook</option>}
              {isOfficer && <option value="punctuality">Punctuality</option>}
              {isOfficer && <option value="round">Round summary</option>}
            </SelectInput>
          </FormField>

          {(kind === 'cashbook' || kind === 'statement') && (
            <>
              <FormField label="From">
                <DatePickerField value={dateFrom} onChange={setDateFrom} />
              </FormField>
              <FormField label="To">
                <DatePickerField value={dateTo} onChange={setDateTo} />
              </FormField>
            </>
          )}

          {kind === 'round' && (
            <FormField label="Round #">
              <TextInput
                type="number"
                min={1}
                value={roundNo}
                onChange={(e) => setRoundNo(Number(e.target.value) || 1)}
              />
            </FormField>
          )}

          {kind === 'statement' && (
            <FormField label="Member">
              <SelectInput
                value={selectedMemberId}
                onChange={(e) => setMemberId(e.target.value)}
              >
                {(membersQuery.data?.items ?? []).map((m) => (
                  <option key={m.id} value={m.id}>
                    #{m.member_no} — {m.display_name}
                  </option>
                ))}
              </SelectInput>
            </FormField>
          )}
        </div>
      </Card>

      {reportQuery.isLoading ? (
        <LoadingState />
      ) : reportQuery.isError || !reportQuery.data ? (
        <ErrorState onRetry={() => void reportQuery.refetch()} />
      ) : (
        <div className="space-y-4">
          {Object.keys(reportQuery.data.summary).length > 0 && (
            <div className="grid gap-3 sm:grid-cols-3">
              {Object.entries(reportQuery.data.summary).map(([k, v]) => (
                <Card key={k} title={k.replaceAll('_', ' ')}>
                  <div className="text-lg font-semibold tabular-nums">{v}</div>
                </Card>
              ))}
            </div>
          )}

          <Card>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b">
                    {reportQuery.data.columns.map((col) => (
                      <th key={col} className="px-3 py-2 font-semibold">
                        {col}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {reportQuery.data.rows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={reportQuery.data.columns.length}
                        className="px-3 py-6 text-center"
                        style={{ color: 'var(--color-text-muted)' }}
                      >
                        No report rows found.
                      </td>
                    </tr>
                  ) : (
                    reportQuery.data.rows.map((r, idx) => (
                      <tr key={idx} className="border-b last:border-b-0">
                        {reportQuery.data.columns.map((col) => (
                          <td key={col} className="px-3 py-2 tabular-nums">
                            {String(r[col] ?? '')}
                          </td>
                        ))}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
