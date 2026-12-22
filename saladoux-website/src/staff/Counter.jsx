import { useEffect, useState } from 'react'
import { ALLERGENS, DIETS } from '../lib/cafe.js'

const KINDS = [['salad', 'Salads'], ['topping', 'Add to a bowl'], ['extra', 'On the side'], ['size', 'Bowl sizes']]
const STATUS = [['on', 'On'], ['sold-out', 'Sold out'], ['off', 'Off']]

const pounds = (pence) => (pence / 100).toFixed(2)

function Ticks({ legend, options, value, onChange }) {
  return (
    <fieldset className="ticks">
      <legend>{legend}</legend>
      {options.map(([id, label]) => (
        <label key={id}><input type="checkbox" checked={value.includes(id)} onChange={(e) => onChange(e.target.checked ? [...value, id] : value.filter((v) => v !== id))} /> {label}</label>
      ))}
    </fieldset>
  )
}

/** Allergens start unknown. Staff have to say "none" on purpose, so an untouched dish never looks safe. */
function DishForm({ item, onSave, onClose }) {
  const [name, setName] = useState(item.name)
  const [price, setPrice] = useState(item.price === null ? '' : pounds(item.price))
  const [diet, setDiet] = useState(item.diet)
  const [allergens, setAllergens] = useState(item.allergens ?? [])
  const [none, setNone] = useState(item.allergens?.length === 0)
  const food = item.kind !== 'size'
  const id = item.id ?? 'new'
  const submit = async (e) => {
    e.preventDefault()
    const changes = { name, diet }
    if (item.kind !== 'salad') changes.price = Math.round(Number(price) * 100)
    if (food) changes.allergens = none ? [] : allergens.length ? allergens : null
    if (await onSave(changes)) onClose()
  }
  return (
    <form className="dish-form" onSubmit={submit}>
      <label htmlFor={`name-${id}`}>Name</label>
      <input id={`name-${id}`} required minLength={2} maxLength={90} value={name} onChange={(e) => setName(e.target.value)} />
      {item.kind === 'salad' ? null : (
        <>
          <label htmlFor={`price-${id}`}>Price in pounds</label>
          <input id={`price-${id}`} required inputMode="decimal" pattern="\d{1,2}(\.\d{1,2})?" title="For example 3.50" value={price} onChange={(e) => setPrice(e.target.value)} />
        </>
      )}
      {food ? (
        <>
          <Ticks legend="Labels" options={Object.entries(DIETS)} value={diet} onChange={setDiet} />
          <Ticks legend="Contains" options={ALLERGENS.map((a) => [a, a])} value={allergens} onChange={(v) => { setAllergens(v); setNone(false) }} />
          <label className="none"><input type="checkbox" checked={none} onChange={(e) => { setNone(e.target.checked); if (e.target.checked) setAllergens([]) }} /> Contains none of the 14 allergens</label>
        </>
      ) : null}
      <div className="ticket__acts">
        <button type="submit" className="act">Save</button>
        <button type="button" className="act act--quiet" onClick={onClose}>Close</button>
      </div>
    </form>
  )
}

export default function Counter({ call }) {
  const [menu, setMenu] = useState(null)
  const [editing, setEditing] = useState('')
  useEffect(() => { call('/menu').then((m) => m && setMenu(m)) }, [call])
  if (!menu) return <p>Loading the counter…</p>
  const save = async (path, method, body) => {
    const latest = await call(path, { method, body })
    if (latest) setMenu(latest)
    return Boolean(latest)
  }
  /** Shows the change at once, and puts it back if the server says no. */
  const setStatus = async (item, status) => {
    const show = (s) => setMenu((m) => m.map((i) => (i.id === item.id ? { ...i, status: s } : i)))
    show(status)
    if (!(await save(`/menu/${item.id}`, 'PATCH', { status }))) show(item.status)
  }
  const lists = KINDS.map(([kind, title]) => (
    <section key={kind} aria-labelledby={`kind-${kind}`}>
      <h2 id={`kind-${kind}`}>{title}</h2>
      <ul className="dishes">
        {menu.filter((i) => i.kind === kind).map((i) => (
          <li key={i.id} className={`dish dish--${i.status}`}>
            <div className="dish__name">
              <b>{i.name}</b>
              <span>
                {i.price === null ? '' : `£${pounds(i.price)}${i.priceConfirmed ? '' : ' (sample)'}. `}
                {kind === 'size' ? `${i.salads} salads` : i.allergens === null ? <span className="bad">Allergens not set</span> : i.allergens.length ? `Contains ${i.allergens.join(', ')}` : 'None of the 14 allergens in the ingredients'}
              </span>
            </div>
            <fieldset className="pick">
              <legend className="sr-only">{i.name}</legend>
              {STATUS.map(([s, label]) => (
                <label key={s}><input type="radio" name={`status-${i.id}`} checked={i.status === s} onChange={() => setStatus(i, s)} /><span>{label}</span></label>
              ))}
            </fieldset>
            <button type="button" className="act act--quiet" aria-expanded={editing === i.id} onClick={() => setEditing(editing === i.id ? '' : i.id)}>Edit<span className="sr-only"> {i.name}</span></button>
            {editing === i.id ? <DishForm item={i} onSave={(changes) => save(`/menu/${i.id}`, 'PATCH', changes)} onClose={() => setEditing('')} /> : null}
          </li>
        ))}
      </ul>
      {kind === 'salad' ? (
        editing === 'new' ? <DishForm item={{ kind: 'salad', name: '', price: null, diet: [], allergens: null }} onSave={(body) => save('/menu', 'POST', body)} onClose={() => setEditing('')} />
          : <button type="button" className="act" onClick={() => setEditing('new')}>Add a salad</button>
      ) : null}
    </section>
  ))
  return (
    <>
      <p>Sold-out dishes come back by themselves the next day. Off hides a dish until you turn it back on.</p>
      {lists}
    </>
  )
}
