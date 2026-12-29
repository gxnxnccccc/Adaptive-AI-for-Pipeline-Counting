import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { dateLocale, getLang, setLang, tx } from '@/lib/i18n'
import LangSwitch from './LangSwitch'

const th = () => screen.getByRole('button', { name: 'ไทย' })
const en = () => screen.getByRole('button', { name: 'English' })

describe('LangSwitch', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.resetModules()
  })

  it('starts in Thai: group label, both 44px buttons, ไทย pressed', () => {
    render(<LangSwitch className="extra" />)
    const group = screen.getByRole('group', { name: 'ภาษา / Language' })
    expect(group).toHaveClass('extra')
    expect(th()).toHaveAttribute('aria-pressed', 'true')
    expect(th()).toHaveAttribute('lang', 'th')
    expect(en()).toHaveAttribute('aria-pressed', 'false')
    expect(en()).toHaveAttribute('lang', 'en')
    expect(en()).toHaveTextContent('EN')
    for (const b of [th(), en()]) expect(b).toHaveClass('min-h-11', 'min-w-11')
    expect(document.documentElement.lang).toBe('th')
  })

  it('EN switches pressed state, <html lang> and localStorage; ไทย reverts all three', () => {
    render(<LangSwitch />)
    fireEvent.click(en())
    expect(en()).toHaveAttribute('aria-pressed', 'true')
    expect(th()).toHaveAttribute('aria-pressed', 'false')
    expect(document.documentElement.lang).toBe('en')
    expect(localStorage.getItem('spds.lang')).toBe('en')
    expect(getLang()).toBe('en')
    expect(tx({ th: 'ท่อ', en: 'Pipe' })).toBe('Pipe')

    fireEvent.click(th())
    expect(th()).toHaveAttribute('aria-pressed', 'true')
    expect(en()).toHaveAttribute('aria-pressed', 'false')
    expect(document.documentElement.lang).toBe('th')
    expect(localStorage.getItem('spds.lang')).toBe('th')
    expect(tx({ th: 'ท่อ', en: 'Pipe' })).toBe('ท่อ')
  })

  it('dates use Thai month names in Thai, with the same CE year in both languages', () => {
    const show = () => new Date(2026, 11, 25).toLocaleString(dateLocale(), { day: '2-digit', month: 'short', year: 'numeric' })
    expect(show()).toMatch(/25 ธ\.ค\..*2026/)
    setLang('en')
    expect(show()).toBe('25 Dec 2026')
  })

  it('tx returns a plain string unchanged', () => {
    expect(tx('DO-1234')).toBe('DO-1234')
  })

  it('a reload picks up the saved language', async () => {
    localStorage.setItem('spds.lang', 'en')
    vi.resetModules()
    const fresh = await import('@/lib/i18n')
    expect(fresh.getLang()).toBe('en')
    expect(document.documentElement.lang).toBe('en')
  })

  it('a bad saved value falls back to Thai', async () => {
    localStorage.setItem('spds.lang', 'fr')
    vi.resetModules()
    const fresh = await import('@/lib/i18n')
    expect(fresh.getLang()).toBe('th')
  })

  it('a localStorage that throws falls back to Thai', async () => {
    vi.stubGlobal('localStorage', {
      getItem: () => {
        throw new Error('blocked')
      },
      setItem: () => {
        throw new Error('blocked')
      },
      removeItem: () => {},
    })
    vi.resetModules()
    const fresh = await import('@/lib/i18n')
    expect(fresh.getLang()).toBe('th')
    fresh.setLang('en') // must not throw
    expect(fresh.getLang()).toBe('en')
  })
})
