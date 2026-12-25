import { act, fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { setLang, useLang } from '@/lib/i18n'
import ConfirmDialog from './ConfirmDialog'
import Toast from './Toast'

const p = (s: string) => ({ th: `ไทย ${s}`, en: s })

beforeEach(() => setLang('en')) // this file queries English only

describe('ConfirmDialog', () => {
  it('mousedown on text inside the box keeps focus; on a button it is left alone', () => {
    render(<ConfirmDialog title={p('Title')} body={p('Body')} yes={p('Yes')} no={p('No')} onYes={vi.fn()} onNo={vi.fn()} />)
    // fireEvent returns false when the handler called preventDefault (so the browser would not move focus).
    expect(fireEvent.mouseDown(screen.getByText('Body'))).toBe(false)
    expect(fireEvent.mouseDown(screen.getByRole('alertdialog'))).toBe(false)
    expect(fireEvent.mouseDown(screen.getByRole('button', { name: /Yes/ }))).toBe(true)
    expect(screen.getByRole('button', { name: /No/ })).toHaveFocus()
  })
})

describe('Toast', () => {
  it('sets only the first occurrence of the DO string in mono', async () => {
    render(<Toast message={{ th: 'DX1 DX1', en: 'Saved DX1 and DX1', mono: 'DX1' }} onClose={vi.fn()} />)
    const toast = await screen.findByTestId('saved-toast')
    expect(toast.querySelectorAll('.font-mono')).toHaveLength(1) // one line, current language only
    expect(toast.querySelector('.font-mono')).toHaveTextContent('DX1')
    expect(toast).toHaveTextContent(/^Saved DX1 and DX1$/)
  })

  it('a toast already on screen follows a language switch (tester)', async () => {
    const msg = { th: 'บันทึก DO DX1 แล้ว', en: 'Saved DO DX1', mono: 'DX1' }
    const onClose = vi.fn()
    // Stands in for the App root, which calls useLang() so a switch re-renders the tree.
    function Root() {
      useLang()
      return <Toast message={msg} onClose={onClose} />
    }
    render(<Root />)
    const toast = await screen.findByTestId('saved-toast')
    expect(toast).toHaveTextContent(/^Saved DO DX1$/)
    act(() => setLang('th'))
    expect(screen.getByTestId('saved-toast')).toHaveTextContent(/^บันทึก DO DX1 แล้ว$/)
    expect(screen.getByTestId('saved-toast').querySelectorAll('.font-mono')).toHaveLength(1)
    act(() => setLang('en'))
    expect(screen.getByTestId('saved-toast')).toHaveTextContent(/^Saved DO DX1$/)
  })
})
