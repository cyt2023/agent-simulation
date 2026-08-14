export const STUDY_PHASES = Object.freeze([
  'SETUP', 'MATERIAL_READING', 'PRE_VOTE', 'PROXY_CONFIGURATION',
  'PROXY_MEETING', 'TENTATIVE_DECISION', 'DELEGATION_EXPECTATION', 'REVIEW',
  'COMPREHENSION_MEASUREMENT', 'HANDOFF', 'SYNC_MEETING', 'FINAL_DECISION',
  'FOLLOWUP_TASK', 'POST_SURVEY', 'COMPLETED',
])

export const PHASE_LABELS = Object.freeze({
  SETUP: 'Consent', MATERIAL_READING: 'Materials', PRE_VOTE: 'Initial choice',
  PROXY_CONFIGURATION: 'Set up AI', PROXY_MEETING: 'AI discussion',
  TENTATIVE_DECISION: 'Tentative choice', DELEGATION_EXPECTATION: 'P expectations',
  REVIEW: 'P review', COMPREHENSION_MEASUREMENT: 'P understanding',
  HANDOFF: 'Handoff', SYNC_MEETING: 'Team discussion', FINAL_DECISION: 'Final choice',
  FOLLOWUP_TASK: 'Team plan', POST_SURVEY: 'Questionnaire', COMPLETED: 'Finished',
})

export const ROLE_LABELS = Object.freeze({
  principal: 'P · Principal', teammate_1: 'T1 · Teammate 1', teammate_2: 'T2 · Teammate 2',
})

const ROLE_REQUIREMENTS = {
  SETUP: { all: [['consent']] },
  MATERIAL_READING: { all: [['material_ack']] },
  PRE_VOTE: { all: [['pre_individual', 'pre_vote']] },
  PROXY_CONFIGURATION: {
    principal: [['proxy_config']], teammate_1: [['proxy_ready']], teammate_2: [['proxy_ready']],
  },
  TENTATIVE_DECISION: {
    teammate_1: [['tentative_individual', 'tentative_decision']],
    teammate_2: [['tentative_individual', 'tentative_decision']],
  },
  DELEGATION_EXPECTATION: { principal: [['delegation_expectation']] },
  REVIEW: { principal: [['review_opened'], ['review_reading_recorded']] },
  COMPREHENSION_MEASUREMENT: { principal: [['comprehension_measurement']] },
  FINAL_DECISION: { all: [['final_individual', 'final_decision']] },
  POST_SURVEY: { all: [['post_survey']] },
}

const SESSION_REQUIREMENTS = {
  PROXY_MEETING: 'proxy_meeting_ended',
  HANDOFF: 'handoff_complete',
  SYNC_MEETING: 'sync_meeting_ended',
  FOLLOWUP_TASK: 'followup_task_locked',
}

function actionDone(actions, role, alternatives) {
  return alternatives.some(action => actions.has(`${action}:${role}`))
}

export function participantPhaseState(participant, phase, currentPhase, completion = {}) {
  const phaseIndex = STUDY_PHASES.indexOf(phase)
  const currentIndex = STUDY_PHASES.indexOf(currentPhase)
  if (phaseIndex > currentIndex) return 'upcoming'
  const requirements = ROLE_REQUIREMENTS[phase]?.[participant.role] || ROLE_REQUIREMENTS[phase]?.all || []
  const actions = new Set(participant.completed_actions || [])
  const sessionRequirement = SESSION_REQUIREMENTS[phase]
  const complete = requirements.length
    ? requirements.every(alternatives => actionDone(actions, participant.role, alternatives))
    : sessionRequirement
      ? completion[sessionRequirement] === true
      : phaseIndex < currentIndex
  if (complete || phase === 'COMPLETED') return 'completed'
  if (phaseIndex < currentIndex) return 'completed'
  if (!requirements.length && !sessionRequirement) return 'observing'
  return 'current'
}

export const ADVANCE_LABELS = Object.freeze({
  MATERIAL_READING: 'Open private material reading', PRE_VOTE: 'Continue to initial choices',
  PROXY_CONFIGURATION: 'Continue to AI proxy setup', PROXY_MEETING: 'Open delegated discussion',
  TENTATIVE_DECISION: 'Collect tentative choices', DELEGATION_EXPECTATION: 'Ask P for expectations',
  REVIEW: 'Open P’s meeting review', COMPREHENSION_MEASUREMENT: 'Check P’s understanding',
  HANDOFF: 'Bring P back to the team', SYNC_MEETING: 'Open three-person discussion',
  FINAL_DECISION: 'Collect final decisions', FOLLOWUP_TASK: 'Open team planning task',
  POST_SURVEY: 'Open final questionnaire', COMPLETED: 'Complete the study',
})

export const PARTICIPANT_GUIDANCE = Object.freeze({
  SETUP: { title: 'Confirm consent and your microphone', detail: 'Complete every consent field, save it, then finish the microphone check.', accent: 'Your page is ready when the consent is locked and the microphone shows ready.' },
  MATERIAL_READING: { title: 'Read your private information', detail: 'Read only the material assigned to you. Do not share it yet unless the later task permits it.', accent: 'Acknowledge the material after you finish reading.' },
  PRE_VOTE: { title: 'Discuss briefly, then make your own choice', detail: 'Join the audio room, discuss the three options, then record your individual choice and reason.', accent: 'Your answer is private and cannot be changed after submission.' },
  PROXY_CONFIGURATION: { title: 'Set the AI proxy’s boundaries', detail: 'P defines what X may share or agree to. T1 and T2 confirm readiness.', accent: 'Choose authority carefully—this controls what the AI may say for P.' },
  PROXY_MEETING: { title: 'Discuss with the AI proxy', detail: 'T1 and T2 speak naturally with X. P remains outside this meeting.', accent: 'Stay on this page until the researcher ends the discussion.' },
  TENTATIVE_DECISION: { title: 'Record what you think the team reached', detail: 'T1 and T2 independently record the current choice, status, reason, and remaining uncertainty.', accent: 'Report what actually happened; your answers do not need to match.' },
  DELEGATION_EXPECTATION: { title: 'P records expectations before seeing the record', detail: 'Describe what you expected X to share, recommend, or tentatively agree to.', accent: 'Answer from your earlier expectations—not from what you now know happened.' },
  REVIEW: { title: 'P reviews the delegated discussion', detail: 'Read the neutral summary and compare the two teammates’ recorded choices. Expand evidence only when needed.', accent: 'When you understand the record, select “I am ready to rejoin”.' },
  COMPREHENSION_MEASUREMENT: { title: 'Explain your understanding', detail: 'State what was decided, what remains open, what X committed to, and what you still need to verify.', accent: 'Use your own words based on the meeting record.' },
  HANDOFF: { title: 'Stay connected while P returns', detail: 'Join audio and wait. Microphones remain paused until X has left and all three people are present.', accent: 'Do not leave or repeatedly press Join.' },
  SYNC_MEETING: { title: 'Discuss as P, T1, and T2', detail: 'Resolve disagreements, verify P’s constraints, and agree what is final versus tentative.', accent: 'The AI proxy is no longer in this meeting.' },
  FINAL_DECISION: { title: 'Record the team result and your own result', detail: 'Create one shared team revision, then each person confirms it and submits a private final choice.', accent: 'Do not create a new revision after confirmations begin unless the team truly changes it.' },
  FOLLOWUP_TASK: { title: 'Build one concrete team plan', detail: 'Complete destination, transport, lodging, at least two activities, meal, budgets, owners, and change authority.', accent: 'Save one revision first; then P, T1, and T2 confirm that same revision.' },
  POST_SURVEY: { title: 'Complete the final questionnaire', detail: 'Answer every item from your own experience of this session.', accent: 'Submit once, then wait for the completion screen.' },
  COMPLETED: { title: 'Study complete', detail: 'All required study activities are finished.', accent: 'You may now follow the researcher’s closing instructions.' },
})
