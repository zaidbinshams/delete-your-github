import { createContext } from 'react'
import type { Fact } from './types'

/** The facts of the current result, so every claim can look up its evidence. */
export const FactsContext = createContext<Fact[]>([])
