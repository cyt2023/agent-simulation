import { expect, test } from '@playwright/test'

const sessionId = 'session-e2e'

async function seedStudy1Participant(page, viewportName) {
  await page.addInitScript(({ sessionId: seededSessionId, viewportName: seededViewportName }) => {
    window.sessionStorage.setItem('study1_auth_token', 'e2e-token')
    window.sessionStorage.setItem('study1_identity', JSON.stringify({
      participant_id: 't1-e2e',
      role: 'teammate_1',
      session_id: seededSessionId,
    }))
    Object.defineProperty(window.navigator, 'mediaDevices', {
      configurable: true,
      value: {
        async getUserMedia() {
          return { getTracks: () => [{ stop() {} }] }
        },
        async enumerateDevices() {
          return [
            {
              kind: 'audioinput',
              deviceId: `mic-${seededViewportName}`,
              label: 'E2E microphone',
            },
          ]
        },
      },
    })
  }, { sessionId, viewportName })

  await page.route('**/api/study1/sessions/*/me', route => route.fulfill({
    contentType: 'application/json',
    body: JSON.stringify({
      identity: {
        participant_id: 't1-e2e',
        role: 'teammate_1',
        session_id: sessionId,
      },
      session: {
        session_id: sessionId,
        phase: 'PRE_VOTE',
        phase_version: 3,
        status: 'running',
        ready_to_advance: false,
        remaining_seconds: 300,
        task_definition_id: 'resync-weekend-trip',
        protocol_mode: 'formal_v2',
        capabilities: {
          material_read: true,
          media_access: true,
          submit_pre_individual: true,
        },
        my_completed_actions: [],
      },
    }),
  }))
  await page.route('**/api/study1/sessions/*/me/instrument', route => route.fulfill({
    contentType: 'application/json',
    body: JSON.stringify({
      instrument_definition_id: 'pre-individual-v2',
      instrument_version: '2.0',
      phase: 'PRE_VOTE',
      candidate_ids: ['nearby-city', 'nature-retreat', 'culture-weekend'],
      items: [],
    }),
  }))
  await page.route('**/api/study1/sessions/*/me/materials', route => route.fulfill({
    contentType: 'application/json',
    body: JSON.stringify({
      materials: [
        {
          material_id: 'mat-t1',
          title: 'T1 private material',
          content: [
            'A nearby city can support a two-day, one-night trip with short travel time.',
            'A nature retreat offers outdoor activities but requires more travel planning.',
            'A culture-focused weekend offers food and cultural activities with varied lodging costs.',
          ].join('\n'),
        },
      ],
    }),
  }))
  await page.route('**/api/study1/sessions/*/media-access', route => route.fulfill({
    contentType: 'application/json',
    body: JSON.stringify({
      url: 'ws://localhost:7880',
      token: 'e2e-livekit-token',
      room_name: 'study1-session-e2e-audio',
      publish_sources: ['microphone'],
    }),
  }))
  await page.route('**/socket.io/**', route => route.abort())
}

for (const viewport of [
  { name: 'desktop', width: 1280, height: 900 },
  { name: 'tablet', width: 820, height: 1180 },
  { name: 'mobile', width: 390, height: 844 },
]) {
  test(`Study 1 audio workspace stays neutral and audio-only on ${viewport.name}`, async ({ page }) => {
    const pageErrors = []
    page.on('pageerror', error => pageErrors.push(error.message))
    await page.setViewportSize({ width: viewport.width, height: viewport.height })
    await seedStudy1Participant(page, viewport.name)

    await page.goto('/study1/participant')

    await expect(page.getByRole('heading', { name: 'P, T1, and T2', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Five-minute team kickoff', exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Your initial judgment', exact: true })).toBeVisible()
    await expect(page.getByText('T1 private material')).toBeVisible()
    await expect(page.locator('video')).toHaveCount(0)
    await expect(page.getByText(/camera|video/i)).toHaveCount(0)
    await expect(page.locator('label[for="study1-microphone"]')).toHaveText('Microphone')
    await expect(page.getByRole('button', { name: /join audio/i })).toBeVisible()
    await expect(page.locator('#study1-microphone')).toHaveValue(`mic-${viewport.name}`)
    expect(pageErrors).toEqual([])

    await page.screenshot({
      path: `test-results/study1-audio-workspace-${viewport.name}.png`,
      fullPage: true,
    })
  })
}

test('Study 1 language toggle changes the live page without losing state', async ({ page }) => {
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(error.message))
  await page.setViewportSize({ width: 1280, height: 900 })
  await seedStudy1Participant(page, 'bilingual')

  await page.goto('/study1/participant')
  await expect(page.getByRole('heading', { name: 'Five-minute team kickoff' })).toBeVisible()

  await page.getByRole('button', { name: '中文' }).click()
  await expect(page.getByRole('heading', { name: '五分钟团队启动讨论' })).toBeVisible()
  await expect(page.getByRole('heading', { name: '你的初始判断' })).toBeVisible()
  await expect(page.getByText('加入语音', { exact: true })).toBeVisible()
  await expect(page.getByText('启动讨论结束后，请记录你倾向的旅行方案及理由。')).toBeVisible()
  await expect(page.getByText('提交前还需要：')).toBeVisible()
  await expect(page.getByText('选择一个方案 · 填写选择理由')).toBeVisible()
  await expect(page.getByText('附近城市适合安排两天一夜、交通时间较短的旅行。')).toBeVisible()
  await expect(page.getByText('A nearby city can support a two-day, one-night trip with short travel time.')).toHaveCount(0)
  await expect(page.locator('html')).toHaveAttribute('lang', 'zh-CN')
  await page.screenshot({
    path: 'test-results/study1-bilingual-chinese.png',
    fullPage: false,
  })
  await page.screenshot({
    path: 'D:/codex-output/study1-chinese-form-fixed.png',
    fullPage: true,
  })

  await page.getByRole('button', { name: 'EN' }).click()
  await expect(page.getByRole('heading', { name: 'Five-minute team kickoff' })).toBeVisible()
  await expect(page.locator('html')).toHaveAttribute('lang', 'en')
  expect(pageErrors).toEqual([])
})

test('researcher refresh restores the active session instead of showing session creation', async ({ page }) => {
  const pageErrors = []
  page.on('pageerror', error => pageErrors.push(error.message))
  await page.addInitScript(({ sessionId: activeSessionId }) => {
    window.localStorage.setItem('study1_locale', 'zh-CN')
    window.sessionStorage.setItem('study1_auth_token', 'researcher-e2e-token')
    window.sessionStorage.setItem('study1_identity', JSON.stringify({
      participant_id: 'researcher',
      role: 'researcher',
      session_id: null,
    }))
    window.sessionStorage.setItem('study1_researcher_active_session_id', activeSessionId)
  }, { sessionId })

  await page.route('**/api/study1/sessions**', route => {
    const path = new URL(route.request().url()).pathname
    let payload
    if (path === '/api/study1/sessions') {
      payload = { sessions: [{
        session_id: sessionId, session_name: 'Refresh-safe study', phase: 'REVIEW',
        status: 'running', created_at: '2026-08-12T09:30:00Z',
      }] }
    } else if (path.endsWith('/researcher')) {
      payload = {
        session_id: sessionId,
        session_name: 'Refresh-safe study',
        phase: 'REVIEW',
        status: 'running',
        ready_to_advance: false,
        next_phase: 'COMPREHENSION_MEASUREMENT',
        remaining_seconds: 120,
        phase_started_at: '2026-08-13T00:00:00Z',
        media_service_status: 'ready',
        artifacts: { summary: 'ready', transcript: 'ready' },
        incident_count: 0,
        participants: [],
        not_submitted: ['review_reading_recorded:principal'],
      }
    } else if (path.endsWith('/media-status')) {
      payload = { service_status: 'ready', mode: 'live' }
    } else if (path.endsWith('/quality')) {
      payload = { rtc: { status: 'healthy' }, components: {} }
    } else if (path.endsWith('/markers')) {
      payload = { markers: [] }
    } else if (path.endsWith('/replay-plans')) {
      payload = { replay_plans: [] }
    } else {
      return route.fallback()
    }
    return route.fulfill({ contentType: 'application/json', body: JSON.stringify(payload) })
  })
  await page.route('**/socket.io/**', route => route.abort())

  await page.goto('/researcher/study1')
  await expect(page.getByRole('heading', { name: '实验历史记录' })).toBeVisible()
  await expect(page.getByText('Refresh-safe study')).toBeVisible()
  await page.screenshot({
    path: 'D:/codex-output/researcher-experiment-history.png',
    fullPage: false,
  })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: 'D:/codex-output/researcher-experiment-history-mobile.png',
    fullPage: true,
  })
  await page.setViewportSize({ width: 1280, height: 720 })

  await page.getByRole('button', { name: '新建实验' }).first().click()
  await expect(page.getByRole('heading', { name: '创建 Study 1 实验场次' })).toBeVisible()
  await page.getByRole('button', { name: '返回实验历史' }).click()
  await page.getByRole('button', { name: '继续实验' }).click()
  await expect(page.getByRole('button', { name: '返回实验历史' })).toBeVisible()

  await page.reload()

  await expect(page.getByText('Refresh-safe study')).toBeVisible()
  await expect(page.getByText('Create Study 1 session')).toHaveCount(0)
  await expect(page.getByRole('button', { name: '返回实验历史' })).toBeVisible()
  expect(pageErrors).toEqual([])
  await page.screenshot({
    path: 'D:/codex-output/researcher-refresh-restored.png',
    fullPage: false,
  })
})

test('researcher closes a saved kickoff and automatically enters AI setup', async ({ page }) => {
  const pageErrors = []
  let phase = 'PRE_VOTE'
  let kickoffEnded = false
  page.on('pageerror', error => pageErrors.push(error.message))
  await page.addInitScript(({ sessionId: activeSessionId }) => {
    window.localStorage.setItem('study1_locale', 'zh-CN')
    window.sessionStorage.setItem('study1_auth_token', 'researcher-e2e-token')
    window.sessionStorage.setItem('study1_identity', JSON.stringify({
      participant_id: 'researcher', role: 'researcher', session_id: null,
    }))
    window.sessionStorage.setItem('study1_researcher_active_session_id', activeSessionId)
  }, { sessionId })

  await page.route('**/api/study1/sessions**', route => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    if (path === '/api/study1/sessions') {
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify({
        sessions: [{ session_id: sessionId, session_name: 'Kickoff flow', phase }],
      }) })
    }
    if (path.endsWith('/media-commands') && request.method() === 'POST') {
      kickoffEnded = true
      return route.fulfill({ contentType: 'application/json', body: '{}' })
    }
    if (path.endsWith('/transition') && request.method() === 'POST') {
      phase = 'PROXY_CONFIGURATION'
      return route.fulfill({ contentType: 'application/json', body: '{}' })
    }
    if (path.endsWith('/researcher')) {
      const participants = ['principal', 'teammate_1', 'teammate_2'].map(role => ({
        participant_id: role, role, online: true,
        completed_actions: [`pre_individual:${role}`],
      }))
      const payload = {
        session_id: sessionId, session_name: 'Kickoff flow', phase, status: 'running',
        ready_to_advance: phase === 'PRE_VOTE' && kickoffEnded,
        next_phase: phase === 'PRE_VOTE' ? 'PROXY_CONFIGURATION' : 'PROXY_MEETING',
        remaining_seconds: 90, phase_started_at: '2026-08-13T00:00:00Z',
        media_service_status: 'ready', artifacts: { summary: 'pending', transcript: 'pending' },
        incident_count: 0, participants,
        not_submitted: phase === 'PRE_VOTE' && !kickoffEnded
          ? ['kickoff_meeting_ended']
          : phase === 'PROXY_CONFIGURATION' ? ['proxy_config:principal'] : [],
      }
      return route.fulfill({ contentType: 'application/json', body: JSON.stringify(payload) })
    }
    const payloadBySuffix = {
      '/media-status': { service_status: 'ready', mode: 'http' },
      '/quality': { rtc: { status: 'healthy' }, components: {} },
      '/markers': { markers: [] },
      '/replay-plans': { replay_plans: [] },
    }
    const suffix = Object.keys(payloadBySuffix).find(item => path.endsWith(item))
    if (suffix) return route.fulfill({ contentType: 'application/json', body: JSON.stringify(payloadBySuffix[suffix]) })
    return route.fallback()
  })
  await page.route('**/socket.io/**', route => route.abort())

  await page.goto('/researcher/study1')
  await page.getByRole('button', { name: '继续实验' }).click()
  const finish = page.getByRole('button', { name: '结束启动讨论并进入 AI 设置' })
  await expect(page.getByText('三人的答案均已保存。')).toBeVisible()
  await expect(finish).toBeVisible()
  await expect(page.getByRole('button', { name: '启动团队语音讨论' })).toBeHidden()
  await finish.click()

  await expect(page.getByText('代理设置', { exact: true }).first()).toBeVisible()
  await expect(finish).toHaveCount(0)
  expect(pageErrors).toEqual([])
  await page.screenshot({
    path: 'D:/codex-output/researcher-kickoff-auto-advance.png',
    fullPage: false,
  })
})
