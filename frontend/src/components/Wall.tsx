import { useEffect, useRef } from 'react'

const CELL = 20
const SQUARE = 15
const CONTENT_WIDTH = 736 // The same as --content in index.css
const WIDE_SCREEN = 1000 // Below this there is no room at the sides

/** How far the squares stay away from the content, as a share of the empty side. */
const CLEARANCE = 0.22
/** How many cells are filled: few near the content, more towards the edge. */
const DENSITY = { inner: 0.12, outer: 0.65 }

/** A fixed "random" number from 0 to 1 per cell, so resizing doesn't reshuffle them. */
function noise(column: number, row: number, seed: number): number {
  const value = Math.sin(column * 127.1 + row * 311.7 + seed * 74.7) * 43758.5453
  return value - Math.floor(value)
}

function pickShade(chance: number): string {
  if (chance > 0.985) return '--danger'
  if (chance > 0.93) return '--square-4'
  if (chance > 0.8) return '--square-3'
  if (chance > 0.62) return '--square-2'
  if (chance > 0.4) return '--square-1'
  return '--square-0'
}

function draw(canvas: HTMLCanvasElement) {
  const width = canvas.clientWidth
  const height = canvas.clientHeight
  const context = canvas.getContext('2d')
  if (!context || width === 0) return

  const scale = window.devicePixelRatio || 1
  canvas.width = width * scale
  canvas.height = height * scale
  context.scale(scale, scale)

  // The canvas needs plain colors, so let the browser work out each variable first.
  const colors = new Map<string, string>()
  function colorOf(variable: string): string {
    if (!colors.has(variable)) {
      canvas.style.color = `var(${variable})`
      colors.set(variable, getComputedStyle(canvas).color)
    }
    return colors.get(variable)!
  }

  const isWide = width >= WIDE_SCREEN
  const side = (width - CONTENT_WIDTH) / 2
  const start = CONTENT_WIDTH / 2 + 30 + side * CLEARANCE
  const columns = Math.ceil(width / 2 / CELL)
  const rows = Math.ceil(height / CELL)

  for (let column = -columns; column < columns; column++) {
    // Counting from the middle keeps both sides balanced at any width.
    const left = width / 2 + column * CELL
    const distance = Math.abs(left + SQUARE / 2 - width / 2) - start
    if (isWide && distance < 0) continue

    const progress = isWide ? Math.min(distance / (side * 0.6), 1) : 1
    const density = DENSITY.inner + progress * (DENSITY.outer - DENSITY.inner)
    for (let row = 0; row < rows; row++) {
      if (noise(column, row, 1) > density) continue
      context.fillStyle = colorOf(pickShade(noise(column, row, 2)))
      context.beginPath()
      context.roundRect(left, row * CELL + 4, SQUARE, SQUARE, 3)
      context.fill()
    }
  }
}

/** Contribution squares beside the content, or a strip on top of narrow screens. */
export default function Wall() {
  const canvas = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const element = canvas.current
    if (!element || typeof ResizeObserver === 'undefined') return
    const redraw = () => draw(element)
    const sizeObserver = new ResizeObserver(redraw)
    sizeObserver.observe(element)
    const theme = window.matchMedia('(prefers-color-scheme: dark)')
    theme.addEventListener('change', redraw)
    return () => {
      sizeObserver.disconnect()
      theme.removeEventListener('change', redraw)
    }
  }, [])

  return <canvas ref={canvas} className="wall" aria-hidden="true" />
}
