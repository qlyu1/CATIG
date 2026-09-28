import { useMediaQuery } from '@vueuse/core'
import { enableAutoUnmount, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, ref } from 'vue'

import { useCardSpotlight } from './useCardSpotlight'

vi.mock('@vueuse/core', () => ({ useMediaQuery: vi.fn(() => ref(true)) }))
enableAutoUnmount(afterEach)

function render() {
  return mount(defineComponent({
    setup: useCardSpotlight,
    template: '<a href="/design" @pointermove="updateSpotlight" @pointerleave="resetSpotlight" @pointercancel="resetSpotlight">Design</a>',
  }))
}

function movePointer(element: HTMLElement, pointerType = 'mouse') {
  element.dispatchEvent(new PointerEvent('pointermove', { pointerType, clientX: 90, clientY: 100 }))
}

describe('card spotlight', () => {
  it('tracks mouse position relative to the card without changing its action', () => {
    const wrapper = render()
    vi.spyOn(wrapper.element, 'getBoundingClientRect').mockReturnValue({ left: 20, top: 40 } as DOMRect)
    movePointer(wrapper.element)
    expect(wrapper.element.style.getPropertyValue('--spotlight-x')).toBe('70px')
    expect(wrapper.element.style.getPropertyValue('--spotlight-y')).toBe('60px')
    expect(wrapper.attributes('href')).toBe('/design')
  })

  it.each(['touch', 'pen'])('leaves %s interaction unmodified', pointerType => {
    const wrapper = render()
    movePointer(wrapper.element, pointerType)
    expect(wrapper.attributes('style')).toBeUndefined()
  })

  it('stops tracking when the device or reduced-motion preference disables it', () => {
    const enabled = ref(true)
    vi.mocked(useMediaQuery).mockReturnValueOnce(enabled)
    const wrapper = render()
    enabled.value = false
    movePointer(wrapper.element)
    expect(wrapper.attributes('style')).toBeUndefined()
    expect(useMediaQuery).toHaveBeenCalledWith('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)')
  })

  it.each(['pointerleave', 'pointercancel'])('clears the highlight position on %s', async event => {
    const wrapper = render()
    movePointer(wrapper.element)
    await wrapper.trigger(event)
    expect(wrapper.element.style.getPropertyValue('--spotlight-x')).toBe('')
    expect(wrapper.element.style.getPropertyValue('--spotlight-y')).toBe('')
  })
})
