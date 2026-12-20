// API IDs are unsigned BIGINT strings. Never convert them to Number.
export function compareMessageIds(left, right) {
  const a = String(left)
  const b = String(right)
  return a.length - b.length || (a === b ? 0 : a < b ? -1 : 1)
}

export function mergeMessages(existing, incoming) {
  const merged = new Map()
  for (const item of [...existing, ...incoming]) {
    merged.set(String(item.id), item)
  }
  return [...merged.values()].sort((a, b) => compareMessageIds(a.id, b.id))
}

// Latest pages that do not overlap the loaded history may omit messages in
// between. Reset to the latest page instead of displaying a misleading gap.
export function mergeLatestPage(existing, latest, olderCursor) {
  const items = latest.items || []
  const known = new Set(existing.map((item) => String(item.id)))
  const overlap = items.some((item) => known.has(String(item.id)))
  if (!existing.length || !overlap) {
    return {
      items: mergeMessages([], items),
      cursor: latest.next_before_id || null,
      reset: true,
    }
  }
  return {
    items: mergeMessages(existing, items),
    cursor: olderCursor,
    reset: false,
  }
}
