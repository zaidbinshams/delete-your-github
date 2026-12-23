import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test } from 'vitest'
import { RESULT } from '../test-data'
import ResultView from './ResultView'

beforeEach(() => {
  render(<ResultView result={RESULT} isNew />)
})
afterEach(cleanup)

/** The card of one repo, found through its heading. */
function card(name: string): HTMLElement {
  return screen.getByRole('heading', { name }).closest('li')!
}

test('shows the overall score and moves focus to the result', () => {
  expect(screen.getByText('42')).toBeTruthy()
  expect(document.activeElement?.textContent).toBe('The honest review of sam')
})

test('explains where the points went, and what was not counted', () => {
  const category = screen.getByText('Tech signal').closest('details')!

  expect(within(category).getByText('0 / 40')).toBeTruthy()
  expect(within(category).getByText('0 of 2 checked repos have test files')).toBeTruthy()
  expect(within(category).getByText('not counted')).toBeTruthy()
})

test('fills the squares to match the score', () => {
  const category = screen.getByText('Tech signal').closest('details')!
  const shades = [...category.querySelectorAll('[data-shade]')].map((square) =>
    square.getAttribute('data-shade'),
  )

  // 37 is three full squares and most of a fourth.
  expect(shades).toEqual(['4', '4', '4', '3', '0', '0', '0', '0', '0', '0'])
})

test('does not draw an unknown score as zero', () => {
  const category = screen.getByText('README quality').closest('details')!

  expect(within(category).getByText('Not enough data')).toBeTruthy()
  expect(category.querySelector('[data-shade]')).toBeNull()
})

test('each claim shows only its own evidence', () => {
  const line = screen.getByText(/just vibes/).closest('li')!

  expect(within(line).getByText('todo-app has no test files')).toBeTruthy()
  expect(within(line).queryByText('No bio')).toBeNull()
})

test('shows backticked names as code', () => {
  const line = screen.getByText(/just vibes/)

  expect(line.querySelector('code')?.textContent).toBe('todo-app')
  expect(line.textContent).not.toContain('`')
})

test('fixes can be ticked off and back on', () => {
  const checkbox = screen.getByRole('checkbox', { name: /Write a bio/ })
  expect(screen.getByText('0 of 2 done')).toBeTruthy()

  fireEvent.click(checkbox)
  expect(screen.getByText('1 of 2 done')).toBeTruthy()

  fireEvent.click(checkbox)
  expect(screen.getByText('0 of 2 done')).toBeTruthy()
})

test('sections follow the agreed order', () => {
  const titles = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)

  expect(titles).toEqual([
    'The roast',
    'What a recruiter notices in 30 seconds',
    'Fix these first',
    'Repo by repo',
  ])
})

test('fixes start as one line and open one by one', () => {
  const first = screen.getByRole('button', { name: /Write a bio/ })
  const details = document.getElementById(first.getAttribute('aria-controls')!)!
  const otherSteps = screen.getByText('Start small.')
  expect(first.getAttribute('aria-expanded')).toBe('false')
  expect(details.hidden).toBe(true)

  fireEvent.click(first)

  expect(first.getAttribute('aria-expanded')).toBe('true')
  expect(details.hidden).toBe(false)
  expect(otherSteps.closest('[hidden]')).not.toBeNull()
})

test('all fixes can be opened and closed at once', () => {
  fireEvent.click(screen.getByRole('button', { name: 'Open all' }))
  expect(document.querySelectorAll('.fix-body[hidden]').length).toBe(0)

  fireEvent.click(screen.getByRole('button', { name: 'Close all' }))
  expect(document.querySelectorAll('.fix-body[hidden]').length).toBe(2)
})

test('repo cards keep "no" and "unknown" apart', () => {
  const signals = within(card('todo-app'))
    .getAllByRole('listitem')
    .map((item) => item.textContent)

  expect(signals).toContain('✗ Tests: no')
  expect(signals).toContain('✓ CI: yes')
  expect(signals).toContain('? License: unknown')
})

test('repo cards show the main facts, with the commit month in UTC', () => {
  expect(within(card('todo-app')).getByText(/TypeScript · 1,200 stars/).textContent).toContain(
    'last commit Mar 2024',
  )
})

test('repos with written feedback come first', () => {
  const names = screen.getAllByRole('heading', { level: 4 }).map((h) => h.textContent)

  expect(names).toEqual(['todo-app', 'notes'])
})

test('links to a live site only when there is one', () => {
  const link = within(card('todo-app')).getByRole('link', { name: 'Open live site' })

  expect(link.getAttribute('href')).toBe('https://todo.example')
  expect(within(card('notes')).queryByText('Open live site')).toBeNull()
})
