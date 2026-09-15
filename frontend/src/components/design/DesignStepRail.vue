<script setup lang="ts">
import type { DesignStep, SaveStatus } from '@/types/design'

interface StepItem {
  id: DesignStep
  label: string
  detail: string
}

const props = defineProps<{
  steps: readonly StepItem[]
  current: DesignStep
  maxUnlocked: number
  saveStatus: SaveStatus
}>()

const emit = defineEmits<{
  select: [step: DesignStep]
}>()
</script>

<template>
  <aside class="step-rail">
    <div class="step-rail__heading">
      <p>{{ $t('design.railEyebrow') }}</p>
      <span :class="['save-state', `save-state--${props.saveStatus}`]">
        <i aria-hidden="true" />
        {{ $t(`design.saveStatus.${props.saveStatus}`) }}
      </span>
    </div>

    <ol>
      <li
        v-for="(step, index) in props.steps"
        :key="step.id"
        :class="{
          'is-current': step.id === props.current,
          'is-complete': index < props.steps.findIndex((item) => item.id === props.current),
        }"
      >
        <button
          type="button"
          :disabled="index > props.maxUnlocked"
          :aria-current="step.id === props.current ? 'step' : undefined"
          @click="emit('select', step.id)"
        >
          <span class="step-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <span class="step-copy">
            <strong>{{ step.label }}</strong>
            <small>{{ step.detail }}</small>
          </span>
        </button>
      </li>
    </ol>

    <div class="rail-note">
      <span aria-hidden="true">⌁</span>
      <p>{{ $t('design.versionNote') }}</p>
    </div>
  </aside>
</template>

<style scoped>
.step-rail {
  position: sticky;
  top: calc(var(--header-height) + 2rem);
  align-self: start;
  overflow: hidden;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-panel);
  background: color-mix(in srgb, var(--surface-raised) 90%, transparent);
  box-shadow: 0 18px 50px rgb(24 61 44 / 8%);
}

.step-rail__heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 1.25rem 1.35rem 1rem;
  border-bottom: 1px solid var(--border-subtle);
}

.step-rail__heading p {
  margin: 0;
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.save-state {
  display: inline-flex;
  gap: 0.4rem;
  align-items: center;
  color: var(--text-muted);
  font-size: 0.72rem;
}

.save-state i {
  width: 0.42rem;
  height: 0.42rem;
  border-radius: 50%;
  background: var(--text-soft);
}

.save-state--saving i { background: #d58d2f; animation: pulse 1s ease-in-out infinite; }
.save-state--saved i { background: var(--accent); }
.save-state--failed i { background: #c45147; }

ol { margin: 0; padding: 0; list-style: none; }

li { position: relative; }

li:not(:last-child)::after {
  position: absolute;
  z-index: 0;
  top: 3.75rem;
  bottom: -0.65rem;
  left: 2.04rem;
  width: 1px;
  background: var(--border-subtle);
  content: '';
}

li.is-complete:not(:last-child)::after { background: var(--accent); }

button {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: 2rem 1fr;
  gap: 0.85rem;
  width: 100%;
  padding: 1rem 1.25rem;
  border: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}

button:disabled { cursor: not-allowed; opacity: 0.42; }
button:not(:disabled):hover { background: color-mix(in srgb, var(--accent-soft) 42%, transparent); }

.step-index {
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border: 1px solid var(--border-strong);
  border-radius: 50%;
  background: var(--surface-raised);
  color: var(--text-soft);
  font-family: var(--font-mono);
  font-size: 0.68rem;
}

.is-current .step-index,
.is-complete .step-index {
  border-color: var(--accent);
  background: var(--accent);
  color: #fff;
}

.step-copy { display: grid; gap: 0.2rem; padding-top: 0.08rem; }
.step-copy strong { color: var(--text-strong); font-size: 0.9rem; }
.step-copy small { color: var(--text-soft); font-size: 0.75rem; line-height: 1.45; }
.is-current .step-copy strong { color: var(--accent); }

.rail-note {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 0.65rem;
  margin: 0.8rem;
  padding: 0.85rem;
  border-radius: var(--radius-card);
  background: color-mix(in srgb, var(--accent-soft) 55%, transparent);
  color: var(--text-muted);
}

.rail-note span { color: var(--accent); font-size: 1.1rem; }
.rail-note p { margin: 0; font-size: 0.72rem; line-height: 1.55; }

@keyframes pulse { 50% { opacity: 0.35; } }

@media (max-width: 900px) {
  .step-rail { position: static; }
  .step-rail ol { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .step-copy small, .rail-note { display: none; }
  .step-copy { min-width: 0; }
  .step-copy strong { font-size: 0.78rem; line-height: 1.5; text-wrap: balance; overflow-wrap: anywhere; }
  li:not(:last-child)::after { top: 2rem; right: -0.5rem; bottom: auto; left: 50%; width: 100%; }
  button { grid-template-columns: 1fr; justify-items: center; padding: 0.8rem 0.4rem; text-align: center; }
}

@media (prefers-reduced-motion: reduce) {
  .save-state--saving i { animation: none; }
}
</style>
