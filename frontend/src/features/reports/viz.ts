// Chart palette: the first three categorical slots, validated as a set for colour-vision
// deficiency (worst pair ΔE 12.6). Two sit under 3:1 contrast on white, so every chart
// also has a table view. Chrome stays grey so only data carries colour.
export const VIZ = {
  series: ['#257de0', '#f47230', '#00b894'],
  grid: '#e7e7e7',
  axis: '#c2c2c2',
  ink: '#191919',
  muted: '#666666',
}

export const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : `${Math.round(v * 100)}%`
