import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'

import ReviewPhase from './ReviewPhase.vue'


vi.mock('../services/study1Api.js', () => ({
  fetchReview: vi.fn(async () => ({
    summary: {
      content: [
        '## 1. Discussion overview',
        '- Human T1 stated: The north route is shorter. [segment:seg-9]',
        '',
        '## 2. Positions and disagreements',
        'No transcript-supported content.',
      ].join('\n'),
    },
    transcript: {
      content: JSON.stringify([
        {
          segment_id: 'seg-9',
          speaker: 'teammate_1',
          start_ms: 100,
          end_ms: 900,
          text: 'The north route is shorter.',
        },
      ]),
    },
    decision_list: [
      { role: 'teammate_1', candidate_id: 'culture_weekend', decision_status: 'open', rationale: 'Food and culture.' },
      { role: 'teammate_2', candidate_id: 'nearby_city', decision_status: 'tentative', rationale: 'Short travel.' },
    ],
  })),
  logReviewUiEvent: vi.fn(async () => ({ accepted: true })),
  sendReviewEventBatch: vi.fn(async () => ({ accepted: true })),
}))

import { sendReviewEventBatch } from '../services/study1Api.js'


beforeEach(() => {
  vi.useRealTimers()
  vi.clearAllMocks()
})


it('renders B transcript JSON as timestamped attributed segments', async () => {
  const wrapper = mount(ReviewPhase, { props: { sessionId: 'session-1' } })
  await flushPromises()
  await wrapper.get('.transcript-toggle').trigger('click')

  expect(wrapper.get('#segment-seg-9').text()).toContain('00:00.100')
  expect(wrapper.get('#segment-seg-9').text()).toContain('T1')
  expect(wrapper.get('#segment-seg-9').text()).toContain('Human')
  expect(wrapper.get('#segment-seg-9').text()).toContain('The north route is shorter.')
})


it('renders a readable summary, hides audit ids, and explains disagreement', async () => {
  const wrapper = mount(ReviewPhase, { props: { sessionId: 'session-1' } })
  await flushPromises()

  expect(wrapper.text()).toContain('Discussion overview')
  expect(wrapper.text()).not.toContain('## 1.')
  expect(wrapper.text()).not.toContain('segment:seg-9')
  expect(wrapper.text()).toContain('Show supporting transcript (1)')
  expect(wrapper.text()).toContain('Different preferences remain')
  expect(wrapper.text()).toContain('Culture-focused weekend')
  expect(wrapper.text()).toContain('Nearby city')
})


it('shows a stable ready state after P confirms review completion', async () => {
  const wrapper = mount(ReviewPhase, { props: { sessionId: 'session-1' } })
  await flushPromises()

  const button = wrapper.findAll('button').find(item => item.text() === 'I am ready to rejoin')
  await button.trigger('click')
  await flushPromises()

  expect(button.text()).toContain('Ready to rejoin')
  expect(button.attributes('disabled')).toBeDefined()
})


it('sends server review telemetry batches for enter and heartbeat events', async () => {
  vi.useFakeTimers()
  const wrapper = mount(ReviewPhase, { props: { sessionId: 'session-1' } })
  await flushPromises()

  expect(sendReviewEventBatch).toHaveBeenCalledWith(
    'session-1',
    expect.objectContaining({
      visit_id: expect.any(String),
      events: [
        expect.objectContaining({ sequence_no: 1, event_type: 'enter' }),
      ],
    }),
  )

  await vi.advanceTimersByTimeAsync(5_000)
  expect(sendReviewEventBatch).toHaveBeenCalledWith(
    'session-1',
    expect.objectContaining({
      events: [
        expect.objectContaining({ event_type: 'heartbeat' }),
      ],
    }),
  )
  wrapper.unmount()
})
