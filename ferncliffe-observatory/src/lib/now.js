import { createContext, useContext } from 'react'

/** The current time, injectable so tests and screenshots can pin a date. */
export const NowContext = createContext(null)

export function useNow() {
  return useContext(NowContext) ?? new Date()
}
