import { Info, TrendingDown, TrendingUp } from 'lucide-react'
import { useState } from 'react'

import type { Lead } from '@/api/types'
import { Badge } from '@/components/ui/Badge'
import { Card, CardHeader } from '@/components/ui/Card'
import { formatRelative } from '@/lib/format'

import { ModelInfoModal } from './ModelInfoModal'
import { ScoreBadge } from './ScoreBadge'

export function ScoreCard({ lead }: { lead: Lead }) {
  const [info, setInfo] = useState(false)
  const factors = lead.score_factors ?? []
  return (
    <Card className="self-start">
      <CardHeader
        title={<span className="flex items-center gap-2">Lead score <Badge tone="purple">Demo model</Badge></span>}
        action={
          <button type="button" onClick={() => setInfo(true)} className="text-slate-500 hover:text-slate-800" aria-label="About this model">
            <Info className="size-4" />
          </button>
        }
      />
      <div className="p-4">
        {lead.score == null ? (
          <p className="text-sm text-slate-500">
            {lead.status === 'converted' ? 'Converted leads are no longer scored.' : 'Not scored yet.'}
          </p>
        ) : (
          <>
            <div className="flex items-baseline gap-3">
              <span className="text-4xl font-semibold tabular-nums text-slate-900">{lead.score}</span>
              <span className="text-sm text-slate-500">/ 100</span>
              <ScoreBadge score={lead.score} band={lead.score_band} className="ml-auto" />
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Estimated chance this lead converts. Updated {formatRelative(lead.scored_at)}.
            </p>
            {factors.length > 0 && (
              <>
                <h3 className="mt-4 text-xs font-medium uppercase tracking-wide text-slate-500">
                  Compared with a typical lead
                </h3>
                <ul className="mt-2 space-y-2">
                  {factors.map((f) => {
                    const up = f.impact > 0
                    return (
                      <li key={f.key} className="flex items-start gap-2 text-sm">
                        {up
                          ? <TrendingUp className="mt-0.5 size-4 shrink-0 text-emerald-600" aria-hidden />
                          : <TrendingDown className="mt-0.5 size-4 shrink-0 text-red-600" aria-hidden />}
                        <span className="min-w-0 flex-1">
                          <span className="text-slate-900">{f.detail}</span>
                          <span className="block text-xs text-slate-500">{f.label}</span>
                        </span>
                        <span className={up ? 'font-medium text-emerald-700' : 'font-medium text-red-700'}>
                          {up ? '+' : '−'}{Math.abs(f.impact)}
                        </span>
                      </li>
                    )
                  })}
                </ul>
              </>
            )}
          </>
        )}
      </div>
      <ModelInfoModal open={info} onClose={() => setInfo(false)} />
    </Card>
  )
}
