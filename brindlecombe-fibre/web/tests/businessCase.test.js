import { describe, expect, it } from 'vitest'
import contract from '../../contract/contract.json'
import { buildCase, pledgeValue, previewPledge } from '../src/lib/businessCase.js'

const R = contract.responses

describe('build case matches the API', () => {
  it.each(contract.business_case_examples.map((e, i) => [i, e]))('example %i', (_i, example) => {
    expect(buildCase(example.input)).toEqual(example.expected)
  })

  it('agrees with every area the API reported', () => {
    for (const area of R.town.areas_detail) {
      const ours = buildCase({
        premises: area.premises,
        pledged: area.pledged,
        monthly_pence: 0,
        vouchers_pence: area.pledged_value_pence,
        build_cost_pence: area.build_cost_pence,
      })
      expect(ours.take_up_met).toBe(area.take_up_met)
      expect(ours.funding_met).toBe(area.funding_met)
      expect(ours.pledges_still_needed).toBe(area.pledges_still_needed)
    }
  })

  it('values a pledge as voucher plus 24 months of margin', () => {
    expect(pledgeValue(3300, 0)).toBe(47520)
    expect(pledgeValue(2600, 150000)).toBe(150000 + 37440)
  })

  it('rejects impossible areas', () => {
    expect(() => buildCase({ premises: 0, pledged: 0, monthly_pence: 0, vouchers_pence: 0, build_cost_pence: 1 })).toThrow()
  })
})

describe('pledge preview', () => {
  const plan = R.plans.plans.find((p) => p.code === 'town-500')

  it('predicts the pledge that tips Station Hill, as the API then did', () => {
    const preview = previewPledge(R.area_station_hill, plan, 0)
    expect(preview.triggers).toBe(true)
    expect(R.pledge_created.triggered_build.area).toBe('BC-03')
    expect(preview.after.take_up).toBeCloseTo(R.area_station_hill_after.take_up, 4)
  })

  it('never triggers an area that is already confirmed', () => {
    expect(previewPledge(R.area_station_hill_after, plan, 0).triggers).toBe(false)
  })

  it('counts a rural voucher towards funding', () => {
    const rural = R.area_upper_brindle
    const withVoucher = previewPledge(rural, plan, 150000).after.value_still_needed_pence
    const without = previewPledge(rural, plan, 0).after.value_still_needed_pence
    expect(without - withVoucher).toBe(150000)
  })
})
