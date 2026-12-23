<script setup lang="ts">
import { referenceLabel } from '@/utils/versionLabels'
import type { DeepReadonly } from 'vue'
import { NAlert, NButton, NCheckbox, NFormItem, NInputNumber, NSelect, NSpin, NSwitch, NTag } from 'naive-ui'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'

import ExpressionContextSelector from '@/components/design/ExpressionContextSelector.vue'
import RegulatoryAdvancedSettings from '@/components/design/RegulatoryAdvancedSettings.vue'
import PreflightTargetTable from '@/components/design/PreflightTargetTable.vue'
import type {
  BusyAction,
  CrisprMode,
  DesignPreflightResponse,
  Species,
  StrategyDraft,
  TranscriptPolicy,
  TssPolicy,
} from '@/types/design'

const props = defineProps<{
  model: DeepReadonly<StrategyDraft>
  mode: CrisprMode
  species: Species
  preflight: DeepReadonly<DesignPreflightResponse> | null
  warningsAcknowledged: boolean
  ready: boolean
  busyAction: BusyAction
  errorCode: string | null
  targetCount?: number
}>()
const { locale, t, te } = useI18n()
const cageActivityHelpId = useId()
const detectionFractionHelpId = useId()
const fallbackHelpId = useId()
const avoidLastExonHelpId = useId()

const emit = defineEmits<{
  update: [patch: Partial<StrategyDraft>]
  runPreflight: []
  acknowledge: [value: boolean]
  back: []
  continue: []
}>()

const tssOptions = computed<Array<{ label: string; value: TssPolicy }>>(() => [
  { label: t('design.review.policy.dominant_active_tss'), value: 'dominant_active_tss' },
  { label: t('design.review.policy.all_active_tss'), value: 'all_active_tss' },
  { label: t('design.review.policy.user_defined_tss'), value: 'user_defined_tss' },
])
const transcriptOptions: Array<{ label: string; value: TranscriptPolicy }> = [
  { label: 'Canonical preferred', value: 'canonical_preferred' },
  { label: 'All coding transcripts', value: 'all_coding_transcripts' },
]
const groupedFindings = computed(() => {
  const grouped = new Map<string, Finding>()
  for (const finding of props.preflight?.findings ?? []) {
    const key = `${finding.severity}:${finding.code}`
    const previous = grouped.get(key)
    grouped.set(key, { ...finding, count: (previous?.count ?? 0) + (finding.count ?? 1) })
  }
  return [...grouped.values()]
})
const warningCount = computed(() => groupedFindings.value.filter(finding => finding.severity === 'warning').length)
const readyTargetCount = computed(
  () => props.preflight?.targets.filter((target) => target.readiness === 'ready').length ?? 0,
)
const skippedTargetCount = computed(() => props.preflight?.skipped_targets?.length ?? 0)
const displayedFindings = computed(
  () => groupedFindings.value.filter(finding => finding.severity !== 'info')
    .sort((a, b) => Number(b.severity === 'blocker') - Number(a.severity === 'blocker')),
)
const scopeFindings = computed(
  () => groupedFindings.value.filter(finding => finding.severity === 'info' && finding.code !== 'TARGET_EVIDENCE_SUMMARY'),
)
const needsCheck = computed(() => !props.preflight || props.preflight.blocker_count > 0)
const preflightAlertType = computed<'error' | 'success' | 'warning'>(() => {
  if ((props.preflight?.blocker_count ?? 0) > 0) return 'error'
  if (warningCount.value > 0 && !props.warningsAcknowledged) return 'warning'
  return 'success'
})
const preflightStatusKey = computed(() => {
  if ((props.preflight?.blocker_count ?? 0) > 0) return 'blocked'
  if (warningCount.value > 0 && !props.warningsAcknowledged) return 'review'
  return 'ready'
})
type Finding = DesignPreflightResponse['findings'][number]

function findingTitle(finding: Finding): string {
  const key = `design.strategy.findings.${finding.code}.title`
  return te(key) ? t(key) : finding.title
}

function findingDescription(finding: Finding): string | null {
  const key = `design.strategy.findings.${finding.code}.description`
  return te(key) ? t(key) : null
}

function formatExpiration(value: string): string {
  return new Intl.DateTimeFormat(locale.value, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function updateTssPolicy(value: TssPolicy): void {
  emit('update', {
    tssPolicy: value,
    ...(value === 'user_defined_tss' ? {} : { customTssBed: '' }),
  })
}
</script>

<template>
  <section class="step-panel">
    <header class="step-header">
      <div class="step-title-row">
        <span class="step-badge">{{ $t('design.stepLabel', { index: '03' }) }}</span>
        <h1>{{ $t('design.strategy.title') }}</h1>
      </div>
      <p>{{ $t('design.strategy.description') }}</p>
    </header>

    <div
      v-if="props.mode !== 'CRISPR-KO'"
      class="form-grid strategy-form-grid"
    >
      <ExpressionContextSelector
        :model="props.model"
        :species="props.species"
        @update="emit('update', $event)"
      />
      <NFormItem
        class="strategy-parameter"
        :label="$t('design.strategy.tssPolicy')"
        :show-feedback="false"
      >
        <NSelect
          :value="props.model.tssPolicy"
          :options="tssOptions"
          @update:value="updateTssPolicy($event as TssPolicy)"
        />
      </NFormItem>
      <NFormItem
        class="strategy-parameter"
        :label="$t('design.strategy.minimumCageActivity')"
      >
        <NInputNumber
          :value="props.model.minimumTpm"
          :input-props="{ 'aria-describedby': cageActivityHelpId }"
          :min="0"
          :max="1000000"
          @update:value="$event !== null && emit('update', { minimumTpm: $event })"
        />
        <template #feedback>
          <span
            :id="cageActivityHelpId"
            class="strategy-field-help"
          >
            {{ $t('design.strategy.minimumCageActivityHelp') }}
          </span>
        </template>
      </NFormItem>
      <NFormItem
        class="strategy-parameter"
        :label="$t('design.strategy.detectionFraction')"
      >
        <NInputNumber
          :value="props.model.minimumDetectionFraction"
          :input-props="{ 'aria-describedby': detectionFractionHelpId }"
          :min="0"
          :max="1"
          :step="0.05"
          @update:value="$event !== null && emit('update', { minimumDetectionFraction: $event })"
        />
        <template #feedback>
          <span
            :id="detectionFractionHelpId"
            class="strategy-field-help"
          >
            {{ $t('design.strategy.detectionFractionHelp') }}
          </span>
        </template>
      </NFormItem>
      <div
        v-if="props.model.tssPolicy !== 'user_defined_tss'"
        class="switch-field form-grid__wide strategy-fallback"
      >
        <strong class="switch-field__title">{{ t('tss.allowFallback') }}</strong>
        <NSwitch
          :value="props.model.allowTssFallback"
          :aria-label="t('tss.allowFallback')"
          :aria-describedby="fallbackHelpId"
          @update:value="emit('update', { allowTssFallback: $event })"
        />
        <p
          :id="fallbackHelpId"
          class="switch-field__help"
        >
          {{ t('tss.fallbackHelp') }}
        </p>
      </div>
      <RegulatoryAdvancedSettings
        :model="props.model"
        class="form-grid__wide"
        @update="emit('update', $event)"
      />
    </div>

    <div
      v-else
      class="form-grid"
    >
      <NFormItem :label="$t('design.strategy.transcriptPolicy')">
        <NSelect
          :value="props.model.transcriptPolicy"
          :options="transcriptOptions"
          @update:value="emit('update', { transcriptPolicy: $event as TranscriptPolicy })"
        />
      </NFormItem>
      <div class="switch-field">
        <strong class="switch-field__title">{{ $t('design.strategy.avoidLastExon') }}</strong>
        <NSwitch
          :value="props.model.avoidLastExon"
          :aria-label="$t('design.strategy.avoidLastExon')"
          :aria-describedby="avoidLastExonHelpId"
          @update:value="emit('update', { avoidLastExon: $event })"
        />
        <p
          :id="avoidLastExonHelpId"
          class="switch-field__help"
        >
          {{ $t('design.strategy.avoidLastExonHelp') }}
        </p>
      </div>
    </div>

    <div class="preflight-zone">
      <div class="preflight-zone__title">
        <div>
          <span>{{ $t('design.strategy.preflightLabel') }}</span>
          <h2>{{ $t('design.strategy.preflightTitle') }}</h2>
        </div>
        <NButton
          :type="needsCheck ? 'primary' : 'default'"
          :secondary="!needsCheck"
          :loading="props.busyAction === 'preflight'"
          :disabled="props.busyAction !== null"
          @click="emit('runPreflight')"
        >
          {{ props.preflight ? $t('design.actions.runAgain') : $t('design.actions.runPreflight') }}
        </NButton>
      </div>

      <NAlert
        v-if="props.errorCode"
        type="error"
      >
        {{ $t('design.errorWithCode', { code: props.errorCode }) }}
      </NAlert>

      <div
        v-if="props.busyAction === 'preflight'"
        class="preflight-loading"
        role="status"
      >
        <NSpin :size="20" />
        <div>
          <strong>{{ $t('design.strategy.checkingGenes', { count: props.targetCount ?? props.preflight?.targets.length ?? 0 }) }}</strong>
          <p>{{ $t('design.strategy.checkingHelp') }}</p>
        </div>
      </div>

      <div
        v-else-if="props.preflight"
        class="preflight-results"
      >
        <NAlert
          role="status"
          :type="preflightAlertType"
          :title="$t(`design.strategy.preflightStatus.${preflightStatusKey}.title`, {
            count: props.preflight.blocker_count,
          })"
          :bordered="false"
          class="preflight-result-banner"
        >
          {{ $t(`design.strategy.preflightStatus.${preflightStatusKey}.description`) }}
        </NAlert>

        <div class="preflight-metrics">
          <article>
            <span>{{ $t('design.strategy.targetReadiness') }}</span>
            <strong>{{ readyTargetCount }} / {{ props.preflight.targets.length }}</strong>
            <small>{{ $t('design.strategy.targetsReady') }}</small>
          </article>
          <article>
            <span>{{ $t(props.preflight.blocker_count ? 'design.strategy.blockers' : 'design.skipped.metric') }}</span>
            <strong>{{ props.preflight.blocker_count || skippedTargetCount }}</strong>
            <small>{{ $t(props.preflight.blocker_count ? 'design.strategy.blockersHelp' : 'design.skipped.metricHelp') }}</small>
          </article>
          <article>
            <span>{{ $t('design.strategy.limitations') }}</span>
            <strong>{{ warningCount }}</strong>
            <small v-if="props.preflight.required_warning_codes.length && !props.warningsAcknowledged">{{ $t('design.strategy.limitationsHelp') }}</small>
          </article>
        </div>

        <section
          v-if="displayedFindings.length"
          class="finding-section"
        >
          <header>
            <h3>{{ $t('design.strategy.findingsTitle') }}</h3>
            <span>{{ $t('design.strategy.findingsHelp') }}</span>
          </header>
          <div class="finding-list">
            <article
              v-for="(finding, index) in displayedFindings"
              :key="`${finding.code}:${index}`"
              :class="`finding--${finding.severity}`"
            >
              <NTag
                :type="finding.severity === 'warning' ? 'warning' : finding.severity === 'blocker' ? 'error' : 'info'"
                :bordered="false"
                size="small"
              >
                {{ $t(`design.strategy.severity.${finding.severity}`) }}
              </NTag>
              <div class="finding-copy">
                <h4>
                  {{ findingTitle(finding) }}
                  <span
                    v-if="(finding.count ?? 1) > 1"
                    class="finding-count"
                  >
                    {{ $t('design.strategy.findingOccurrences', { count: finding.count }) }}
                  </span>
                </h4>
                <p v-if="findingDescription(finding)">
                  {{ findingDescription(finding) }}
                </p>
                <code>{{ finding.code }}</code>
              </div>
            </article>
          </div>
        </section>

        <PreflightTargetTable
          :targets="props.preflight.targets"
          :skipped-gene-ids="props.preflight.skipped_targets?.map(target => target.gene_id) ?? []"
        />

        <details
          v-if="scopeFindings.length"
          class="method-scope"
        >
          <summary>{{ $t('design.strategy.methodScope') }}</summary>
          <ul>
            <li
              v-for="finding in scopeFindings"
              :key="finding.code"
            >
              {{ findingDescription(finding) ?? findingTitle(finding) }}
            </li>
          </ul>
        </details>

        <div class="preflight-reference">
          <div>
            <span>{{ $t('design.strategy.referenceRelease') }}</span>
            <strong>{{ referenceLabel(props.preflight.preflight.reference_release_id) }}</strong>
          </div>
          <div>
            <span>{{ $t('design.strategy.validUntil') }}</span>
            <strong>{{ formatExpiration(props.preflight.preflight.expires_at) }}</strong>
          </div>
        </div>

        <div
          v-if="props.preflight.required_warning_codes.length"
          class="warning-acknowledgement"
        >
          <NCheckbox
            :checked="props.warningsAcknowledged"
            @update:checked="emit('acknowledge', $event)"
          >
            {{ $t('design.strategy.acknowledgeWarnings') }}
          </NCheckbox>
          <small>{{ $t('design.strategy.acknowledgeWarningsHelp') }}</small>
        </div>
      </div>

      <div
        v-else
        class="preflight-empty"
      >
        <span aria-hidden="true">◎</span>
        <p>{{ $t('design.strategy.preflightEmpty') }}</p>
      </div>
    </div>

    <footer class="step-actions step-actions--split">
      <NButton
        secondary
        size="large"
        @click="emit('back')"
      >
        {{ $t('design.actions.back') }}
      </NButton>
      <NButton
        :type="props.ready ? 'primary' : 'default'"
        :secondary="!props.ready"
        size="large"
        :disabled="!props.ready || props.busyAction !== null"
        @click="emit('continue')"
      >
        {{ $t('design.actions.continueReview') }}
      </NButton>
    </footer>
  </section>
</template>

<style scoped src="./step-panel.css" />

<style scoped>
.preflight-loading { display: flex; align-items: center; gap: 0.8rem; padding: 1.4rem 0 0.3rem; }
.preflight-loading strong { font-size: 0.85rem; color: var(--text-strong); font-variant-numeric: tabular-nums; }
.preflight-loading p { margin: 0.3rem 0 0; color: var(--text-muted); font-size: 0.76rem; }
.finding-count { margin-left: 0.4rem; color: var(--text-soft); font-size: 0.72rem; font-weight: 400; font-variant-numeric: tabular-nums; }
.method-scope { color: var(--text-muted); font-size: 0.8rem; line-height: 1.6; }
.method-scope summary { cursor: pointer; color: var(--text-strong); }
.method-scope li + li { margin-top: 0.4rem; }
.strategy-form-grid {
  --strategy-label-width: 195px;
  grid-template-columns: minmax(0, 1fr);
  container: strategy-form / inline-size;
}

.strategy-parameter {
  margin-block-end: 0.5rem;
}

.strategy-fallback {
  display: flex;
  flex-wrap: wrap;
}

.strategy-fallback > .switch-field__help {
  flex-basis: 100%;
}

.strategy-parameter :deep(.n-input-number),
.strategy-parameter :deep(.n-select) {
  width: 100%;
  min-width: 0;
}

.strategy-field-help {
  display: block;
  color: var(--text-muted);
  font-size: 0.75rem;
  line-height: 1.6;
}

/* Keep Naive UI's stacked fields on narrow panels. On wider panels its
   existing label, control and feedback slots form one row per parameter. */
@container strategy-form (min-width: 42rem) {
  .strategy-form-grid > .strategy-parameter,
  .strategy-form-grid > .strategy-fallback,
  .strategy-form-grid > .context-field {
    column-gap: 1.25rem;
    align-items: center;
  }

  .strategy-form-grid > .strategy-fallback {
    display: grid;
    grid-template-columns: var(--strategy-label-width) minmax(0, 1fr);
    justify-items: start;
  }

  .strategy-form-grid > .strategy-parameter {
    grid-template-areas: 'label blank feedback';
    grid-template-columns: var(--strategy-label-width) 180px minmax(0, 1fr);
    grid-template-rows: auto;
  }

  .strategy-form-grid > .context-field {
    grid-template-areas: 'label blank' '. feedback';
    grid-template-columns: var(--strategy-label-width) minmax(0, 1fr);
    grid-template-rows: auto auto;
  }

  .context-field :deep(.n-form-item-label),
  .strategy-parameter :deep(.n-form-item-label),
  .strategy-parameter :deep(.n-form-item-feedback-wrapper:not(:empty)) {
    min-height: 0;
    padding: 0;
  }
}
</style>
