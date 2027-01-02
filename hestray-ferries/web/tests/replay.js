/** Answers requests with what the real API said when the contract was recorded. */
export function makeReplay(contract) {
  const say = (name) => ({ status: contract[name].status, body: contract[name].response })
  const codes = { car: contract.book_car.response, lorry: contract.book_standby.response }
  let cancelled = false
  return (method, address, body) => {
    const url = new URL(address, 'http://localhost')
    const path = url.pathname.replace(/^\/api/, '')
    const ask = url.searchParams
    if (path === '/ship') return say('ship')
    if (path === '/busy') return say('busy')
    if (path === '/tightest') return say('tightest')
    if (path === '/sailings') {
      if (ask.get('day') === '2029-01-01') return say('bad_day')
      if (ask.get('origin') === 'HSK') return say('friday_back')
      return say(ask.get('day') === '2027-05-23' ? 'sunday' : 'friday')
    }
    if (path.endsWith('/fit')) {
      const type = body.vehicle?.type
      if (path.includes('nope')) return say('no_sailing')
      if (!type) return say('fit_foot')
      if (path.includes(contract.tightest.response.code)) return say(type === 'lorry' ? 'fit_full' : body.destination === 'HSK' ? 'fit_through' : 'fit_tight')
      if (path.includes('270523-1')) return say('fit_moves')
      return say(type === 'lorry' ? 'fit_lorry' : 'fit_car')
    }
    if (path === '/bookings') return say(body.standby ? 'book_standby' : body.vehicle?.type === 'lorry' ? 'book_full' : 'book_car')
    const standby = path.includes(codes.lorry.reference)
    const right = body?.code === (standby ? codes.lorry : codes.car).code
    if (!right) return say('wrong_code')
    if (path.endsWith('/cancel')) {
      cancelled = true
      return say('cancel_car')
    }
    return say(standby ? 'view_standby' : cancelled ? 'view_cancelled' : 'view_car')
  }
}
