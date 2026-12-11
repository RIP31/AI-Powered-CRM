import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { ErrorState, Spinner } from '@/components/ui/States'
import { formatDate, humanize } from '@/lib/format'

import { useModelCard } from './api'

const pct = (v: number | undefined) => (v == null ? '—' : `${(v * 100).toFixed(1)}%`)
const num = (v: number | undefined) => (v == null ? '—' : v.toFixed(3))

export function ModelInfoModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { data: card, isLoading, error } = useModelCard(open)
  return (
    <Modal open={open} onClose={onClose} title="About the lead score"
      footer={<Button variant="secondary" onClick={onClose}>Close</Button>}>
      {isLoading && <Spinner />}
      {error && <ErrorState error={error} />}
      {card && (
        <div className="space-y-4 text-sm text-slate-700">
          <p className="rounded-md bg-violet-50 px-3 py-2 text-violet-800">{card.disclaimer}</p>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
            <dt className="text-slate-500">Algorithm</dt><dd>{humanize(card.algorithm)}</dd>
            <dt className="text-slate-500">Trained</dt><dd>{formatDate(card.trained_at)} on {card.training_rows.toLocaleString()} leads</dd>
            <dt className="text-slate-500">Test ROC AUC</dt><dd>{num(card.test_metrics.roc_auc)}</dd>
            <dt className="text-slate-500">Best possible AUC</dt><dd>{num(card.test_metrics.oracle_roc_auc)}</dd>
            <dt className="text-slate-500">Conversion rate</dt><dd>{pct(card.test_metrics.base_rate)}</dd>
            <dt className="text-slate-500">Bands</dt>
            <dd>Hot ≥ {pct(card.bands.hot)}, warm ≥ {pct(card.bands.warm)}</dd>
          </dl>
          <div>
            <h3 className="font-medium text-slate-900">Models compared (5-fold cross-validation)</h3>
            <ul className="mt-1 space-y-0.5">
              {Object.entries(card.comparison).map(([name, m]) => (
                <li key={name} className="flex justify-between">
                  <span>{humanize(name)}{name === card.algorithm && ' (chosen)'}</span>
                  <span className="tabular-nums">{num(m.cv_roc_auc_mean)} ± {num(m.cv_roc_auc_std)}</span>
                </li>
              ))}
            </ul>
          </div>
          <p className="text-xs text-slate-500">
            "Best possible" scores leads with the true probabilities used to generate the synthetic data, so it
            is the ceiling any model could reach. Version {card.version}.
          </p>
        </div>
      )}
    </Modal>
  )
}
