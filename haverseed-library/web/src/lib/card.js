/** The library card for this visit. Session storage: closing the tab signs you out. */
import { useSyncExternalStore } from 'react'

const KEY = 'haverseed.card'
const listeners = new Set()

const read = () => {
  try {
    return window.sessionStorage.getItem(KEY) ?? ''
  } catch {
    return ''
  }
}

export function setCard(card) {
  try {
    if (card) window.sessionStorage.setItem(KEY, card)
    else window.sessionStorage.removeItem(KEY)
  } catch {
    // Without storage the card has to be typed again on the next page.
  }
  listeners.forEach((tell) => tell())
}

export const useCard = () =>
  useSyncExternalStore((tell) => {
    listeners.add(tell)
    return () => listeners.delete(tell)
  }, read)
