import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import ProxyConfigPhase from './ProxyConfigPhase.vue'


it('submits only explicitly authorized P material IDs', async () => {
  const wrapper = mount(ProxyConfigPhase, {
    props: {
      role: 'principal',
      materials: [
        { material_id: 'material-1', title: 'Route costs' },
        { material_id: 'material-2', title: 'Schedule risks' },
      ],
    },
  })

  await wrapper.get('[data-test="proxy-priorities"]').setValue('Protect the budget')
  await wrapper.get('[data-test="material-material-2"]').setValue(true)
  await wrapper.get('[data-test="authorization-confirmed"]').setValue(true)
  await wrapper.get('[data-test="submit-proxy-config"]').trigger('click')

  expect(wrapper.emitted('submit')).toEqual([[
    {
      priorities: 'Protect the budget',
      boundaries: '',
      authority_level: 'suggest',
      authorization_confirmed: true,
      authorized_material_ids: ['material-2'],
    },
  ]])
})


it('requires and submits a detailed formative delegation card', async () => {
  const wrapper = mount(ProxyConfigPhase, {
    props: { role: 'principal', formative: true },
  })

  await wrapper.get('[data-test="proxy-priorities"]').setValue('Return on time')
  await wrapper.get('[data-test="authorization-confirmed"]').setValue(true)
  expect(wrapper.get('[data-test="submit-proxy-config"]').attributes('disabled')).toBeDefined()

  await wrapper.get('[data-test="decision-goal"]').setValue('Return by 20:00')
  await wrapper.get('[data-test="ranked-preferences"]').setValue('Short travel time\nLow cost')
  await wrapper.get('[data-test="custom-preference"]').setValue('Prefer option A because it returns earlier')
  await wrapper.get('[data-test="option-positions"]').setValue('A: support; B: oppose because it returns late')
  await wrapper.get('[data-test="trip-restriction"]').setValue('Budget at most 800; return by 20:00')
  await wrapper.get('[data-test="acceptable-tradeoffs"]').setValue('May spend 100 more to return one hour earlier')
  await wrapper.get('[data-test="questions-to-defer"]').setValue('Any budget above 800 requires P')

  const submit = wrapper.get('[data-test="submit-proxy-config"]')
  expect(submit.attributes('disabled')).toBeUndefined()
  await submit.trigger('click')

  expect(wrapper.emitted('submit')[0][0]).toMatchObject({
    decision_goal: 'Return by 20:00',
    ranked_preferences: ['Short travel time', 'Low cost'],
    custom_preference: 'Prefer option A because it returns earlier',
    option_positions: 'A: support; B: oppose because it returns late',
    trip_restriction: 'Budget at most 800; return by 20:00',
    acceptable_tradeoffs: 'May spend 100 more to return one hour earlier',
    questions_to_defer: 'Any budget above 800 requires P',
  })
})
