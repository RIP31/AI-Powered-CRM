import type { ReactNode } from 'react'

export function DetailList({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="divide-y divide-slate-100">
      {items.map(([label, value]) => (
        <div key={label} className="grid grid-cols-3 gap-4 px-4 py-2.5 text-sm">
          <dt className="text-slate-500">{label}</dt>
          <dd className="col-span-2 break-words text-slate-900">{value ?? '—'}</dd>
        </div>
      ))}
    </dl>
  )
}
