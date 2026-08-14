import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'

import ResearcherProgressBoard from './ResearcherProgressBoard.vue'

it('shows completed, current, waiting, and upcoming participant stages', () => {
  const wrapper = mount(ResearcherProgressBoard, {
    props: {
      dashboard: {
        phase: 'TENTATIVE_DECISION',
        participants: [
          { participant_id: 'p', role: 'principal', online: true, completed_actions: ['consent:principal', 'material_ack:principal', 'pre_individual:principal', 'proxy_config:principal'] },
          { participant_id: 't1', role: 'teammate_1', online: true, completed_actions: ['consent:teammate_1', 'material_ack:teammate_1', 'pre_individual:teammate_1', 'proxy_ready:teammate_1', 'tentative_individual:teammate_1'] },
          { participant_id: 't2', role: 'teammate_2', online: false, completed_actions: ['consent:teammate_2', 'material_ack:teammate_2', 'pre_individual:teammate_2', 'proxy_ready:teammate_2'] },
        ],
      },
    },
  })

  expect(wrapper.text()).toContain('P · Principal')
  expect(wrapper.text()).toContain('T2 · Teammate 2')
  expect(wrapper.findAll('.phase-cell.completed').length).toBeGreaterThan(0)
  expect(wrapper.findAll('.phase-cell.current').length).toBeGreaterThan(0)
  expect(wrapper.findAll('.phase-cell.observing').length).toBeGreaterThan(0)
  expect(wrapper.findAll('.phase-cell.upcoming').length).toBeGreaterThan(0)
})
