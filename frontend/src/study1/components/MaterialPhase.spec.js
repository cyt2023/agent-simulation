import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import MaterialPhase from './MaterialPhase.vue'


it('explains the formative preference ranking and prevents duplicate priorities', async () => {
  const wrapper = mount(MaterialPhase, {
    props: {
      formative: true,
      materials: [{ material_id: 'm1', title: 'Private card', content: 'Return before 6 PM.' }],
    },
  })

  expect(wrapper.text()).toContain('Preference 1 is most important')
  expect(wrapper.text()).toContain('There is no correct answer')
  const selects = wrapper.findAll('select')
  await selects[0].setValue('short_travel_time')

  const duplicate = selects[1].find('option[value="short_travel_time"]')
  expect(duplicate.attributes('disabled')).toBeDefined()
})
