import { describe, expect, it, vi } from 'vitest'

import {
  buildTaskAccessLink,
  clearLocationFragment,
  parseTaskAccessFragment,
} from '@/utils/taskAccessLink'

const ACCESS_TOKEN = `tat_${'a'.repeat(43)}`

describe('task access links', () => {
  it('builds a task URL with the credential only in the fragment', () => {
    const link = buildTaskAccessLink('tsk_test/value', ACCESS_TOKEN, 'http://10.126.126.2:3320')
    const url = new URL(link)

    expect(url.pathname).toBe('/tasks/tsk_test%2Fvalue')
    expect(url.search).toBe('')
    expect(url.hash).toBe(`#access_token=${ACCESS_TOKEN}`)
  })

  it('parses exactly one valid access token', () => {
    expect(parseTaskAccessFragment(`#access_token=${ACCESS_TOKEN}`)).toEqual({
      status: 'valid',
      accessToken: ACCESS_TOKEN,
    })
  })

  it.each([
    `#access_token=${ACCESS_TOKEN}&access_token=${ACCESS_TOKEN}`,
    `#access_token=${ACCESS_TOKEN}&source=email`,
    '#access_token=tat_short',
    '#access_token=',
  ])('rejects an invalid access fragment: %s', (hash) => {
    expect(parseTaskAccessFragment(hash)).toEqual({ status: 'invalid' })
  })

  it('leaves ordinary page anchors alone', () => {
    expect(parseTaskAccessFragment('#task-results')).toEqual({ status: 'absent' })
  })

  it('removes the fragment without changing the path or query', () => {
    window.history.replaceState({}, '', `/tasks/tsk_test?view=summary#access_token=${ACCESS_TOKEN}`)
    const replaceState = vi.spyOn(window.history, 'replaceState')

    clearLocationFragment()

    expect(replaceState).toHaveBeenLastCalledWith({}, '', '/tasks/tsk_test?view=summary')
    expect(window.location.hash).toBe('')
  })
})
