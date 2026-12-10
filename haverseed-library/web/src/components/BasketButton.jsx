import { addToBasket, removeFromBasket, useBasket } from '../lib/basket.js'

export default function BasketButton({ variety, className = '' }) {
  const chosen = useBasket().includes(variety.slug)
  if (variety.packets === 0) return <p className="packet__none">None to lend this season</p>
  return (
    <button
      type="button"
      className={`button ${chosen ? 'button--chosen' : ''} ${className}`}
      aria-pressed={chosen}
      onClick={() => (chosen ? removeFromBasket : addToBasket)(variety.slug)}
    >
      {chosen ? 'In your basket' : 'Borrow a packet'}
      <span className="visually-hidden"> of {variety.name}</span>
    </button>
  )
}
