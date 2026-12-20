import assert from 'node:assert/strict'
import test from 'node:test'
import { compareMessageIds, mergeLatestPage, mergeMessages } from '../src/utils/message-history.js'

test('message IDs above Number.MAX_SAFE_INTEGER remain distinct and sorted', () => {
  assert.ok(compareMessageIds('9007199254740993', '9007199254740992') > 0)
  assert.ok(compareMessageIds('100', '99') > 0)
  const messages = mergeMessages([{ id: '9007199254740993' }], [{ id: '9007199254740992' }])
  assert.deepEqual(messages.map((m) => m.id), ['9007199254740992', '9007199254740993'])
})

test('incoming data updates existing messages and avoids duplicates', () => {
  const result = mergeMessages(
    [{ id: '2', read_at: null }, { id: '1' }],
    [{ id: '2', read_at: '2026-12-19T12:00:00Z' }, { id: '3' }],
  )
  assert.deepEqual(result.map((m) => m.id), ['1', '2', '3'])
  assert.ok(result[1].read_at)
})

test('overlapping newest page keeps loaded old history and cursor', () => {
  const result = mergeLatestPage(
    [{ id: '3' }, { id: '4' }],
    { items: [{ id: '5' }, { id: '4' }], next_before_id: '4' },
    '3',
  )
  assert.deepEqual(result.items.map((m) => m.id), ['3', '4', '5'])
  assert.equal(result.cursor, '3')
  assert.equal(result.reset, false)
})

test('non-overlapping latest page resets history to avoid a message gap', () => {
  const result = mergeLatestPage(
    [{ id: '1' }, { id: '2' }],
    { items: [{ id: '9' }, { id: '8' }], next_before_id: '8' },
    null,
  )
  assert.deepEqual(result.items.map((m) => m.id), ['8', '9'])
  assert.equal(result.cursor, '8')
  assert.equal(result.reset, true)
})
