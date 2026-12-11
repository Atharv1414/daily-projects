import { createContext, useContext, useEffect, useReducer } from 'react'
import { basketReducer, loadBasket, saveBasket } from '../lib/basket.js'

const BasketContext = createContext(null)

export function BasketProvider({ children, initial }) {
  const [lines, dispatch] = useReducer(basketReducer, initial, (start) => start ?? loadBasket())
  useEffect(() => saveBasket(lines), [lines])
  return <BasketContext.Provider value={{ lines, dispatch }}>{children}</BasketContext.Provider>
}

export function useBasket() {
  const value = useContext(BasketContext)
  if (!value) throw new Error('useBasket needs a BasketProvider')
  return value
}
