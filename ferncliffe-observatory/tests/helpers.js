import { describe as describeSky } from '../src/components/SkyChart.jsx'
export { limitingMagnitude, skyAt } from '../src/lib/sky.js'

export const describeIsFine = (sky) => /Saturn/.test(describeSky(sky)) && /Dark sky/.test(describeSky(sky))
