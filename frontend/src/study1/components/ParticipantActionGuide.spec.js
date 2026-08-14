import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import ParticipantActionGuide from './ParticipantActionGuide.vue'

it('emphasizes the current participant action and completion state', async () => {
  const wrapper = mount(ParticipantActionGuide, {
    props: { phase: 'FOLLOWUP_TASK', role: 'teammate_1', completed: false },
  })
  expect(wrapper.text()).toContain('Build one concrete team plan')
  expect(wrapper.text()).toContain('at least two activities')

  await wrapper.setProps({ completed: true })
  expect(wrapper.text()).toContain('Saved successfully')
  expect(wrapper.text()).toContain('next task will appear automatically')
})
