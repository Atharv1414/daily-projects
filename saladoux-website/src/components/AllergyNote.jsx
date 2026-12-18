import { CAFE } from '../lib/cafe.js'
import { tel } from './Layout.jsx'

export default function AllergyNote() {
  return (
    <p className="notice notice--allergy">
      <strong>Allergies:</strong> the (vg) and (gf) labels show vegan and gluten-free dishes, not every allergen. If you have an
      allergy, ask at the counter before you order, or call <a href={tel(CAFE.phone)}>{CAFE.phone}</a>.
    </p>
  )
}
