import type { ScoreBand } from '@/api/types'
import { cn } from '@/lib/cn'

const styles: Record<ScoreBand, string> = {
  hot: 'bg-red-50 text-red-700 ring-red-200',
  warm: 'bg-amber-50 text-amber-800 ring-amber-200',
  cold: 'bg-sky-50 text-sky-700 ring-sky-200',
}

export function ScoreBadge({ score, band, className }: {
  score: number | null | undefined
  band: ScoreBand | null | undefined
  className?: string
}) {
  if (score == null || !band) return <span className="text-slate-400">—</span>
  return (
    <span
      className={cn('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums ring-1 ring-inset', styles[band], className)}
      title={`Lead score ${score}/100 (${band}). Demo model.`}
    >
      {score}
      <span className="font-medium capitalize">{band}</span>
    </span>
  )
}
