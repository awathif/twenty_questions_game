/**
 * @param {'won' | 'lost' | 'playing'} status
 * @param {string | null} answer
 * @param {number} used
 */
export function outcomeCopy(status, answer, used) {
  if (status === 'won') {
    const moves = `${used} ${used === 1 ? 'move' : 'moves'}`
    return {
      heading: 'YOU WIN!',
      eyebrow: 'CASE SOLVED',
      answer,
      message: `You found ${answer} in ${moves}. Your instincts were right.`,
      symbol: '✳',
    }
  }
  if (status === 'lost') {
    return {
      heading: 'The mystery got away.',
      eyebrow: 'OUT OF QUESTIONS',
      answer,
      message: `The answer was ${answer}. Start a fresh case and try again.`,
      symbol: '⌁',
    }
  }
  return null
}
