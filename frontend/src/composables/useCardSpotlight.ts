import { useMediaQuery } from '@vueuse/core'

/** A local pointer highlight, with no animation loop or reactive pointer state. */
export function useCardSpotlight() {
  const enabled = useMediaQuery('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)')

  function updateSpotlight(event: PointerEvent) {
    if (!enabled.value || event.pointerType !== 'mouse') return
    const card = event.currentTarget
    if (!(card instanceof HTMLElement)) return
    const bounds = card.getBoundingClientRect()
    card.style.setProperty('--spotlight-x', `${event.clientX - bounds.left}px`)
    card.style.setProperty('--spotlight-y', `${event.clientY - bounds.top}px`)
  }

  function resetSpotlight(event: PointerEvent) {
    const card = event.currentTarget
    if (!(card instanceof HTMLElement)) return
    card.style.removeProperty('--spotlight-x')
    card.style.removeProperty('--spotlight-y')
  }

  return { updateSpotlight, resetSpotlight }
}
