import { afterEach, describe, expect, it, vi } from 'vitest'
import { newId } from '@/lib/id'

const V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/
const real = globalThis.crypto

function expectFiveUniqueV4() {
  const ids = Array.from({ length: 5 }, () => newId())
  for (const id of ids) expect(id).toMatch(V4)
  expect(new Set(ids).size).toBe(5)
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('newId', () => {
  it('uses crypto.randomUUID when there is one (https / localhost)', () => {
    const spy = vi.spyOn(real, 'randomUUID')
    expectFiveUniqueV4()
    expect(spy).toHaveBeenCalledTimes(5)
    spy.mockRestore()
  })

  it('plain http on the LAN (no randomUUID): builds a v4 id from getRandomValues', () => {
    const getRandomValues = vi.fn((a: Uint8Array) => real.getRandomValues(a))
    vi.stubGlobal('crypto', { getRandomValues })
    expectFiveUniqueV4()
    expect(getRandomValues).toHaveBeenCalledTimes(5)
  })

  it('no crypto at all: still a v4-format id', () => {
    vi.stubGlobal('crypto', undefined)
    expectFiveUniqueV4()
  })
})
