import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getHealth } from '@/lib/api'
import { preparePhoto } from '@/lib/prepare'
import App from './App'

vi.mock('@/lib/api', () => ({
  uploadImages: vi.fn(),
  getHealth: vi.fn(),
  getStats: vi.fn(() => new Promise(() => {})),
  listRecords: vi.fn(() => new Promise(() => {})),
  getDailyStats: vi.fn(() => new Promise(() => {})),
}))
// Preparing a photo never finishes here: the row just stays queued (no decode in jsdom).
vi.mock('@/lib/prepare', () => ({ preparePhoto: vi.fn(() => new Promise(() => {})) }))
const health = vi.mocked(getHealth)

function Where() {
  return <output data-testid="path">{useLocation().pathname}</output>
}
// Waits for the mount-time /health check to settle, so its state update lands inside act().
async function renderAt(path: string) {
  const r = render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Where />
    </MemoryRouter>,
  )
  await act(async () => {})
  return r
}
const path = () => screen.getByTestId('path')
// This file stays in Thai (the default language): every query below targets Thai text only.
const idField = () => screen.getByLabelText(/^รหัสพนักงาน/)
const pwField = () => screen.getByLabelText(/^รหัสผ่าน/)
const signedIn = () => localStorage.setItem('spds.operator', 'OP-07')

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  health.mockReset().mockResolvedValue(true)
})

async function signIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(idField(), 'OP-7')
  await user.type(pwField(), 'spds')
  await user.click(screen.getByRole('button', { name: /เข้าสู่ระบบ/ }))
}

describe('routes + auth', () => {
  it('protected route redirects to login when logged out', async () => {
    await renderAt('/dashboard')
    expect(path()).toHaveTextContent('/login')
    expect(idField()).toBeInTheDocument()
  })

  it('/ goes to login, then to /processing after login', async () => {
    const user = userEvent.setup()
    await renderAt('/')
    await signIn(user)
    expect(await screen.findByRole('heading', { name: /ถ่าย \/ อัปโหลดรูป/ }, { timeout: 3000 })).toBeInTheDocument()
    expect(path()).toHaveTextContent('/processing')
    expect(localStorage.getItem('spds.operator')).toBe('OP-7')
  })

  it.each(['/nope', '/new', '/records'])('%s goes to /processing when signed in', async (p) => {
    signedIn()
    await renderAt(p)
    expect(path()).toHaveTextContent('/processing')
  })

  it('/result without a detection session goes to /processing', async () => {
    signedIn()
    await renderAt('/result')
    expect(path()).toHaveTextContent('/processing')
  })

  it('/login when already signed in goes to /processing', async () => {
    signedIn()
    await renderAt('/login')
    expect(path()).toHaveTextContent('/processing')
  })

  it('empty form is blocked', async () => {
    const user = userEvent.setup()
    await renderAt('/login')
    await user.type(idField(), 'OP-7') // password still empty
    await user.click(screen.getByRole('button', { name: /เข้าสู่ระบบ/ }))
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(localStorage.getItem('spds.operator')).toBeNull()
  })

  it('shows the demo-login note', async () => {
    await renderAt('/login')
    expect(screen.getByText(/ระบบเดโม ใช้รหัสพนักงานใดก็ได้/)).toBeInTheDocument()
  })

  it('logout returns to /login', async () => {
    const user = userEvent.setup()
    await renderAt('/login')
    await signIn(user)
    // Sidebar (desktop) and top bar (phone) both have a logout button; CSS hides one.
    // Sign-in lands after the crew's 0.95 s jump (WELCOME_MS), so wait longer than findBy's 1 s default.
    await user.click((await screen.findAllByRole('button', { name: /ออกจากระบบ/ }, { timeout: 3000 }))[0])
    expect(path()).toHaveTextContent('/login')
    expect(idField()).toBeInTheDocument()
    expect(localStorage.getItem('spds.operator')).toBeNull()
  })
})

describe('AppShell', () => {
  it('shows the operator, page title and 2 nav items with no Records link', async () => {
    signedIn()
    await renderAt('/dashboard')
    expect(screen.getAllByText('OP-07').length).toBeGreaterThan(0)
    expect(screen.getByRole('heading', { level: 1, name: /แดชบอร์ด/ })).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /แดชบอร์ด/ })[0]).toHaveAttribute('aria-current', 'page')
    expect(screen.getAllByRole('link', { name: /ตรวจนับใหม่/ })[0]).not.toHaveAttribute('aria-current')
    expect(screen.queryByRole('link', { name: /Records|รายการ/ })).not.toBeInTheDocument()
  })

  it('2-step flow: step 1 is current on /processing, no flow on /dashboard', async () => {
    signedIn()
    const { unmount } = await renderAt('/processing')
    const current = screen.getByTestId('flow').querySelectorAll('[aria-current="step"]')
    expect(current).toHaveLength(1)
    expect(current[0]).toHaveTextContent(/1.*ถ่าย \/ อัปโหลด/)
    unmount()
    await renderAt('/dashboard')
    expect(screen.queryByTestId('flow')).not.toBeInTheDocument()
  })

  it('API chip: checking while /health is pending', async () => {
    health.mockReturnValue(new Promise(() => {}))
    signedIn()
    await renderAt('/processing')
    expect(screen.getByTestId('api-status')).toHaveAttribute('data-api', 'checking')
    expect(screen.getByTestId('api-status')).toHaveAccessibleName(/กำลังตรวจสอบ API/)
  })

  it('API chip: online', async () => {
    signedIn()
    await renderAt('/processing')
    expect(await screen.findByRole('status', { name: /API ออนไลน์/ })).toHaveAttribute('data-api', 'online')
  })

  it('API chip: offline', async () => {
    health.mockResolvedValue(false)
    signedIn()
    await renderAt('/processing')
    expect(await screen.findByRole('status', { name: /API ออฟไลน์/ })).toHaveAttribute('data-api', 'offline')
  })
})

// The ไทย | EN flag switch. AppShell has two copies (phone bar + page title, one hidden by CSS): use the first.
const langBtn = (name: 'ไทย' | 'English') => screen.getAllByRole('button', { name })[0]

describe('language switch', () => {
  it('EN then ไทย changes the page title both ways; localStorage and <html lang> follow', async () => {
    const user = userEvent.setup()
    signedIn()
    await renderAt('/dashboard')
    const h1 = () => screen.getByRole('heading', { level: 1 })
    expect(h1()).toHaveTextContent(/^แดชบอร์ด$/)
    expect(document.documentElement.lang).toBe('th')

    await user.click(langBtn('English'))
    expect(h1()).toHaveTextContent(/^Dashboard$/)
    expect(localStorage.getItem('spds.lang')).toBe('en')
    expect(document.documentElement.lang).toBe('en')
    for (const b of screen.getAllByRole('button', { name: 'English' })) expect(b).toHaveAttribute('aria-pressed', 'true')

    await user.click(langBtn('ไทย'))
    expect(h1()).toHaveTextContent(/^แดชบอร์ด$/)
    expect(localStorage.getItem('spds.lang')).toBe('th')
    expect(document.documentElement.lang).toBe('th')
  })

  it('on /processing a photo row survives a switch (re-render in place, no remount)', async () => {
    const user = userEvent.setup()
    URL.createObjectURL = vi.fn(() => 'blob:fake')
    URL.revokeObjectURL = vi.fn()
    signedIn()
    await renderAt('/processing')
    await user.upload(screen.getByLabelText(/^แตะเพื่อเลือกรูป/), new File(['x'], 'IMG_1.jpg', { type: 'image/jpeg' }))
    const row = within(screen.getByTestId('queue-rows')).getByRole('listitem')
    expect(row).toHaveTextContent('IMG_1.jpg')
    expect(within(row).getByText('รอส่ง')).toBeInTheDocument()

    await user.click(langBtn('English'))
    // Same DOM node, now in English: the queue state was kept.
    expect(within(screen.getByTestId('queue-rows')).getByRole('listitem')).toBe(row)
    expect(within(row).getByText('Queued')).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/^New detection$/)
  })

  it('on /login the switch keeps the typed Operator ID', async () => {
    const user = userEvent.setup()
    await renderAt('/login')
    const id = idField()
    await user.type(id, 'OP-7')
    await user.click(langBtn('English'))
    expect(screen.getByLabelText(/^Operator ID/)).toBe(id)
    expect(id).toHaveValue('OP-7')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/^Sign in$/)
  })
})

// Tester additions: single-language rendering, event-time messages, one visible switch per breakpoint.
const THAI = /[\u0E00-\u0E7F]/
const SWITCH = 'ภาษา / Language'
// Visible text of `el` without the switch itself (its "ไทย" button is Thai on purpose in both modes).
function textWithoutSwitch(el: HTMLElement) {
  const copy = el.cloneNode(true) as HTMLElement
  copy.querySelectorAll('[role="group"][aria-label="ภาษา / Language"]').forEach((g) => g.remove())
  return copy.textContent ?? ''
}

describe('language switch: one language at a time (tester)', () => {
  it('/login in Thai shows no English labels; in English shows no Thai text at all', async () => {
    const user = userEvent.setup()
    await renderAt('/login')
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/^เข้าสู่ระบบ$/)
    expect(screen.getByRole('checkbox', { name: /^จดจำการเข้าสู่ระบบ$/ })).toBeInTheDocument()
    expect(screen.queryByText(/Keep me signed in/)).toBeNull()
    expect(screen.queryByText(/Demo login, not real security/)).toBeNull()
    expect(screen.queryByText(/Operator ID/)).toBeNull()
    expect(screen.getByRole('button', { name: /^เข้าสู่ระบบ$/ })).toBeInTheDocument()

    await user.click(langBtn('English'))
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(/^Sign in$/)
    expect(screen.getByRole('checkbox', { name: /^Keep me signed in$/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Sign in$/ })).toBeInTheDocument()
    expect(textWithoutSwitch(document.body)).not.toMatch(THAI)
  })

  it('/dashboard shell: Thai mode has no English nav/title; English mode has no Thai in the shell', async () => {
    const user = userEvent.setup()
    signedIn()
    await renderAt('/dashboard')
    for (const l of screen.getAllByRole('link', { name: /แดชบอร์ด/ })) expect(l).not.toHaveTextContent(/Dashboard/)
    expect(screen.queryByRole('link', { name: /New detection|Dashboard/ })).toBeNull()
    expect(screen.queryByText(/^Logout$/)).toBeNull()

    await user.click(langBtn('English'))
    expect(screen.queryByRole('link', { name: /แดชบอร์ด|ตรวจนับใหม่/ })).toBeNull()
    expect(screen.getAllByRole('link', { name: /Dashboard/ }).length).toBeGreaterThan(0)
    // Shell = sidebar + phone bar + page header (the Dashboard body is still loading here).
    const shell = [document.querySelector('aside'), document.querySelector('header'), ...screen.getAllByRole('button', { name: 'Logout' }).map((b) => b.parentElement)]
    for (const part of shell) {
      expect(part).not.toBeNull()
      expect(textWithoutSwitch(part as HTMLElement)).not.toMatch(THAI)
    }
  })
})

describe('language switch: messages set during an event follow a switch (tester)', () => {
  it('a Processing notice (not an image) changes language after it was shown', async () => {
    const user = userEvent.setup({ applyAccept: false })
    signedIn()
    await renderAt('/processing')
    await user.upload(screen.getByLabelText(/^แตะเพื่อเลือกรูป/), new File(['x'], 'notes.txt', { type: 'text/plain' }))
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent('notes.txt ไม่ใช่ไฟล์รูป')

    await user.click(langBtn('English'))
    expect(screen.getByRole('alert')).toHaveTextContent(/^notes\.txt is not an image$/)
    await user.click(langBtn('ไทย'))
    expect(screen.getByRole('alert')).toHaveTextContent(/^notes\.txt ไม่ใช่ไฟล์รูป$/)
  })

  it("a row error (can't read photo) changes language after it was shown", async () => {
    vi.mocked(preparePhoto).mockRejectedValueOnce(new Error('decode'))
    const user = userEvent.setup()
    signedIn()
    await renderAt('/processing')
    await user.upload(screen.getByLabelText(/^แตะเพื่อเลือกรูป/), new File(['x'], 'bad.jpg', { type: 'image/jpeg' }))
    const row = within(screen.getByTestId('queue-rows')).getByRole('listitem')
    expect(await within(row).findByText(/อ่านรูปไม่ได้/)).toBeInTheDocument()
    expect(row).not.toHaveTextContent(/Can't read this photo/)

    await user.click(langBtn('English'))
    expect(within(row).getByText(/Can't read this photo/)).toBeInTheDocument()
    expect(row).not.toHaveTextContent(/อ่านรูปไม่ได้/)
  })
})

describe('language switch: one visible copy per breakpoint (tester)', () => {
  it('shell: the phone-bar copy sits in a desk:hidden bar; the header copy is hidden below desk', async () => {
    signedIn()
    await renderAt('/dashboard')
    const groups = screen.getAllByRole('group', { name: SWITCH })
    expect(groups).toHaveLength(2)
    const phone = groups.filter((g) => g.closest('.desk\\:hidden'))
    const desk = groups.filter((g) => g.classList.contains('hidden') && g.classList.contains('desk:inline-grid'))
    expect(phone).toHaveLength(1)
    expect(desk).toHaveLength(1)
    expect(phone[0]).not.toBe(desk[0])
    expect(desk[0].closest('.desk\\:hidden')).toBeNull() // the header copy is not also inside the phone bar
    expect(phone[0]).not.toHaveClass('hidden')
  })

  it('/login has exactly one switch, always shown', async () => {
    await renderAt('/login')
    const groups = screen.getAllByRole('group', { name: SWITCH })
    expect(groups).toHaveLength(1)
    expect(groups[0]).not.toHaveClass('hidden')
    expect(groups[0].closest('.hidden, .desk\\:hidden')).toBeNull()
    expect(groups[0].parentElement).toContainElement(screen.getByRole('heading', { level: 1 })) // in the card, beside the title
  })

  it('/login button: the wave drawing is hidden from screen readers and out of the button name', async () => {
    await renderAt('/login')
    expect(screen.getByTestId('wave-decor')).toHaveAttribute('aria-hidden', 'true')
    expect(screen.getByRole('button', { name: /^เข้าสู่ระบบ$/ })).toContainElement(screen.getByTestId('wave-decor'))
  })
})
