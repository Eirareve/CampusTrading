import test from 'node:test'
import assert from 'node:assert/strict'
import { accepterNameOf, canShowContact, moderationBlockReason } from '../../src/features/profile-admin/model.js'

test('active errands block destructive moderation while preserving restore and historical moderation', () => {
  for (const status of ['in_progress', 'pending_confirm']) {
    const row = { status, moderation_status: 'normal', is_deleted: false }
    assert.ok(moderationBlockReason('errands', row, 'take-down'))
    assert.ok(moderationBlockReason('errands', row, 'delete'))
    assert.equal(moderationBlockReason('errands', row, 'restore'), '')
  }
  for (const status of ['pending', 'completed']) {
    assert.equal(moderationBlockReason('errands', { status }, 'delete'), '')
  }
  assert.equal(moderationBlockReason('products', { status: 'on_sale' }, 'take-down'), '')
  assert.ok(moderationBlockReason('products', { is_deleted: true }, 'delete'))
})

test('private details hide contact information after closure, moderation or deletion', () => {
  for (const [kind, openStatus, closedStatus] of [
    ['products', 'on_sale', 'off_shelf'],
    ['lost-found', 'searching', 'resolved'],
    ['errands', 'pending_confirm', 'completed'],
  ]) {
    const row = { status: openStatus, moderation_status: 'normal', contact_info: 'private contact' }
    assert.equal(canShowContact(kind, row), true)
    assert.equal(canShowContact(kind, { ...row, status: closedStatus }), false)
    assert.equal(canShowContact(kind, { ...row, moderation_status: 'taken_down' }), false)
    assert.equal(canShowContact(kind, { ...row, is_deleted: true }), false)
  }
  assert.equal(canShowContact('products', null), false)
  assert.equal(canShowContact('unknown', { moderation_status: 'normal' }), false)
})

test('admin errand DTOs with an accepter id are not displayed as unaccepted', () => {
  assert.equal(accepterNameOf({ accepter_id: '3' }), '用户 #3')
  assert.equal(accepterNameOf({ accepter_id: '3', accepter_nickname: '周同学' }), '周同学')
  assert.equal(accepterNameOf({ accepter_id: null }), '等待接单')
})
