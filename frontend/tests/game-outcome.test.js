import assert from 'node:assert/strict'
import test from 'node:test'

import { outcomeCopy } from '../app/utils/gameOutcome.js'

test('winning outcome gives an explicit win heading and move count', () => {
  assert.deepEqual(outcomeCopy('won', 'elephant', 3), {
    heading: 'YOU WIN!', eyebrow: 'CASE SOLVED', answer: 'elephant',
    message: 'You found elephant in 3 moves. Your instincts were right.', symbol: '✳',
  })
})

test('losing outcome announces the loss and reveals the answer', () => {
  assert.deepEqual(outcomeCopy('lost', 'telescope', 20), {
    heading: 'The mystery got away.', eyebrow: 'OUT OF QUESTIONS', answer: 'telescope',
    message: 'The answer was telescope. Start a fresh case and try again.', symbol: '⌁',
  })
})

test('active games have no end-of-round copy', () => {
  assert.equal(outcomeCopy('playing', null, 4), null)
})
