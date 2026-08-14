import { beforeEach, describe, expect, it } from 'vitest'
import {
  getStudy1Locale,
  setStudy1Locale,
  translateStudy1Text,
} from './i18n.js'

describe('Study 1 bilingual interface', () => {
  beforeEach(() => {
    localStorage.clear()
    setStudy1Locale('en')
  })

  it('persists an explicitly selected locale', () => {
    setStudy1Locale('zh-CN')
    expect(getStudy1Locale()).toBe('zh-CN')
    expect(localStorage.getItem('study1_locale')).toBe('zh-CN')
    expect(document.documentElement.lang).toBe('zh-CN')
  })

  it('translates fixed and dynamic experiment copy without changing data values', () => {
    expect(translateStudy1Text('Consent and identity confirmation', 'zh-CN'))
      .toBe('知情同意与身份确认')
    expect(translateStudy1Text('Stage 3 of 5', 'zh-CN')).toBe('第 3 阶段，共 5 阶段')
    expect(translateStudy1Text('nearby_city', 'zh-CN')).toBe('附近城市')
    expect(translateStudy1Text('nearby_city', 'en')).toBe('nearby_city')
  })

  it('translates the formative instruments and AI delegation terms', () => {
    expect(translateStudy1Text('What commitments did X make?', 'zh-CN'))
      .toBe('X 做出了哪些承诺？')
    expect(translateStudy1Text('Submit proxy configuration', 'zh-CN'))
      .toBe('提交并锁定代理配置')
  })

  it('translates multiline materials and dynamic form guidance', () => {
    const facts = [
      'A nearby city can support a two-day, one-night trip with short travel time.',
      'A nature retreat offers outdoor activities but requires more travel planning.',
      'A culture-focused weekend offers food and cultural activities with varied lodging costs.',
    ].join('\n')

    expect(translateStudy1Text(facts, 'zh-CN')).not.toMatch(/[A-Za-z]{4}/)
    expect(translateStudy1Text('choose one option · write your reason', 'zh-CN'))
      .toBe('选择一个方案 · 填写选择理由')
    expect(translateStudy1Text('Preference 1 (most important)', 'zh-CN'))
      .toBe('偏好 1（最重要）')
    expect(translateStudy1Text('Current stage: P review', 'zh-CN'))
      .toBe('当前阶段：P 回顾会议')
  })
})
