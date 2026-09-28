<script setup lang="ts">
import type { DeepReadonly } from 'vue'
import { computed, ref } from 'vue'
import { NAlert, NButton, NFormItem, NInput, NTag } from 'naive-ui'
import { useI18n } from 'vue-i18n'

import type { BusyAction, DesignPreflightResponse, DesignSpecification, SaveStatus } from '@/types/design'
import SkippedTargetsNotice from '@/components/common/SkippedTargetsNotice.vue'
import { algorithmLabel, referenceLabel } from '@/utils/versionLabels'

const props = defineProps<{
  specification: DeepReadonly<DesignSpecification> | null
  preflight: DeepReadonly<DesignPreflightResponse> | null
  contextLabel: string
  saveStatus: SaveStatus
  busyAction: BusyAction
  errorCode: string | null
  canSubmit: boolean
  notificationEmail: string
}>()
const { locale, t, te } = useI18n()

const emit = defineEmits<{
  back: []
  updateNotificationEmail: [value: string]
  submit: []
}>()

const specificationJson = computed(() => JSON.stringify(props.specification, null, 2))
const configurationExpanded = ref(false)
const visibleTargets = computed(() => props.specification?.targets.slice(0, 12) ?? [])
const hiddenTargetCount = computed(
  () => Math.max((props.specification?.targets.length ?? 0) - visibleTargets.value.length, 0),
)
const visibleWarnings = computed(() => (props.specification?.acknowledged_warnings ?? [])
  .filter(code => code !== 'TARGETS_SKIPPED' || !props.specification?.skipped_targets?.length))
const acknowledgedWarningCount = computed(() => visibleWarnings.value.length)
const matchedSampleCount = computed(() => {
  const strategy = props.specification?.strategy
  return strategy?.kind === 'regulatory' ? (strategy.matched_sample_ids?.length ?? 0) : 0
})
const plannedGuideCount = computed(
  () =>
    (props.specification?.targets.length ?? 0) *
    (props.specification?.experiment.guides_per_gene ?? 0),
)
const contextName = computed(() => {
  const strategy = props.specification?.strategy
  return strategy?.kind === 'regulatory' ? props.contextLabel.trim() || strategy.context_id : ''
})
const distinctCellType = computed(() => {
  const strategy = props.specification?.strategy
  const cellType = strategy?.kind === 'regulatory' ? strategy.cell_type?.trim() : ''
  return cellType && cellType !== contextName.value ? cellType : ''
})
const selectedEvidenceCount = computed(
  () => props.preflight?.targets.reduce((total, target) => total + target.selected_count, 0) ?? 0,
)

function formatExpiration(value: string): string {
  return new Intl.DateTimeFormat(locale.value, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

function warningLabel(code: string): string {
  const key = `design.strategy.findings.${code}.title`
  return te(key) ? t(key) : code
}
</script>

<template>
  <section class="step-panel review-panel">
    <header class="step-header">
      <div class="step-title-row">
        <span class="step-badge">{{ $t('design.stepLabel', { index: '04' }) }}</span>
        <h1>{{ $t('design.review.title') }}</h1>
      </div>
    </header>

    <template v-if="props.specification && props.preflight">
      <NAlert
        type="success"
        :bordered="false"
        :title="$t('design.review.readyTitle')"
        class="review-ready"
      />

      <dl class="review-summary">
        <div class="review-summary__project">
          <dt>{{ $t('design.review.project') }}</dt>
          <dd>{{ props.specification.project.name }}</dd>
        </div>
        <div>
          <dt>{{ $t('design.review.targets') }}</dt>
          <dd>{{ props.specification.targets.length }}</dd>
        </div>
        <div>
          <dt>{{ $t('design.review.plannedGuides') }}</dt>
          <dd>{{ plannedGuideCount }}</dd>
        </div>
      </dl>

      <div class="review-columns">
        <section class="review-section">
          <header>
            <h2>{{ $t('design.review.experiment') }}</h2>
          </header>
          <dl class="review-definition-list">
            <div>
              <dt>{{ $t('design.review.organism') }}</dt>
              <dd>{{ $t(`design.review.species.${props.specification.organism.species}`) }} · {{ props.specification.organism.assembly }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.mode') }}</dt>
              <dd>{{ props.specification.experiment.mode }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.system') }}</dt>
              <dd>{{ props.specification.experiment.nuclease }} · {{ props.specification.experiment.pam }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.guidesPerGene') }}</dt>
              <dd>{{ props.specification.experiment.guides_per_gene }}</dd>
            </div>
          </dl>
        </section>

        <section class="review-section">
          <header>
            <h2>{{ $t('design.review.strategy') }}</h2>
          </header>
          <dl
            v-if="props.specification.strategy.kind === 'regulatory'"
            class="review-definition-list"
          >
            <div class="review-definition-list__span-two">
              <dt>{{ $t('design.review.expressionContext') }}</dt>
              <dd>{{ contextName }}</dd>
            </div>
            <div
              v-if="distinctCellType"
              class="review-definition-list__span-two"
            >
              <dt>{{ $t('design.review.cellType') }}</dt>
              <dd>{{ distinctCellType }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.tssPolicy') }}</dt>
              <dd>{{ $t(`design.review.policy.${props.specification.strategy.tss_policy}`) }}</dd>
            </div>
            <div v-if="props.specification.strategy.tss_policy !== 'user_defined_tss'">
              <dt>{{ $t('design.review.expressionThreshold') }}</dt>
              <dd>{{ props.specification.strategy.minimum_cage_activity ?? props.specification.strategy.minimum_tpm }} TPM · {{ Math.round(props.specification.strategy.minimum_detection_fraction * 100) }}%</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.expressionDataSource') }}</dt>
              <dd>{{ $t(`design.strategy.dataSources.${props.specification.strategy.data_source ?? 'FANTOM5'}`) }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.matchedSampleIds') }}</dt>
              <dd>
                {{ matchedSampleCount
                  ? $t('design.review.specifiedSamples', { count: matchedSampleCount })
                  : $t('design.review.allContextSamples') }}
              </dd>
            </div>
            <div v-if="props.specification.strategy.tss_policy !== 'user_defined_tss'">
              <dt>{{ $t('design.review.allowFallback') }}</dt>
              <dd>{{ props.specification.strategy.allow_tss_fallback ? $t('design.review.enabled') : $t('design.review.disabled') }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.includeAlternativeTss') }}</dt>
              <dd>{{ props.specification.strategy.include_alternative_tss ? $t('design.review.enabled') : $t('design.review.disabled') }}</dd>
            </div>
            <div
              v-if="props.specification.strategy.custom_tss_bed"
            >
              <dt>{{ $t('design.strategy.customTssBed') }}</dt>
              <dd>{{ props.specification.strategy.custom_tss_bed.split('\n').filter(Boolean).length }} BED records</dd>
            </div>
          </dl>
          <dl
            v-else
            class="review-definition-list review-definition-list--three"
          >
            <div>
              <dt>{{ $t('design.review.transcriptPolicy') }}</dt>
              <dd>{{ $t(`design.review.policy.${props.specification.strategy.transcript_policy}`) }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.targetRegion') }}</dt>
              <dd>{{ $t('design.review.codingSequence') }}</dd>
            </div>
            <div>
              <dt>{{ $t('design.review.lastExon') }}</dt>
              <dd>{{ props.specification.strategy.avoid_last_exon ? $t('design.review.avoided') : $t('design.review.included') }}</dd>
            </div>
          </dl>
        </section>
      </div>

      <section class="review-section review-targets">
        <header class="review-targets__header">
          <h2>{{ $t('design.review.targetList') }}</h2>
          <NTag
            size="small"
            :bordered="false"
          >
            {{ $t('design.review.includedGenes', { count: props.specification.targets.length }) }}
          </NTag>
        </header>
        <div class="review-target-list">
          <div
            v-for="target in visibleTargets"
            :key="target.gene_id"
          >
            <strong>{{ target.gene_symbol }}</strong>
            <code>{{ target.gene_id }}</code>
          </div>
          <span v-if="hiddenTargetCount">
            {{ $t('design.review.moreTargets', { count: hiddenTargetCount }) }}
          </span>
        </div>
        <SkippedTargetsNotice
          :targets="props.specification.skipped_targets ?? []"
          planned
        />
      </section>

      <div
        v-if="acknowledgedWarningCount"
        class="review-limitations"
      >
        <div>
          <strong>{{ $t('design.review.limitationsConfirmed', { count: acknowledgedWarningCount }) }}</strong>
        </div>
        <div>
          <NTag
            v-for="code in visibleWarnings"
            :key="code"
            size="small"
            type="warning"
            :bordered="false"
          >
            {{ warningLabel(code) }}
          </NTag>
        </div>
      </div>

      <details
        class="specification-details"
        @toggle="configurationExpanded = ($event.target as HTMLDetailsElement).open"
      >
        <summary>{{ $t('design.review.configurationDetails') }}</summary>
        <dl class="review-definition-list">
          <div>
            <dt>{{ $t('design.review.specificationVersion') }}</dt>
            <dd>{{ props.specification.schema_version }}</dd>
          </div>
          <div>
            <dt>{{ $t('design.review.algorithmProfile') }}</dt>
            <dd>
              {{ algorithmLabel(props.specification.experiment.algorithm_profile?.id) }}
              ·
              {{ props.specification.experiment.algorithm_profile?.version ?? '—' }}
            </dd>
          </div>
          <div>
            <dt>{{ $t('design.review.reference') }}</dt>
            <dd>{{ referenceLabel(props.specification.preflight.reference_release_id) }}</dd>
          </div>
          <div v-if="props.specification.strategy.kind === 'regulatory'">
            <dt>{{ $t('design.review.contextId') }}</dt>
            <dd>{{ props.specification.strategy.context_id }}</dd>
          </div>
          <div>
            <dt>{{ $t('design.review.evidence') }}</dt>
            <dd>{{ selectedEvidenceCount }}</dd>
          </div>
        </dl>
        <h3>{{ $t('design.review.rawConfiguration') }}</h3>
        <pre v-if="configurationExpanded">{{ specificationJson }}</pre>
      </details>

      <p class="review-expiration">
        <span>{{ $t('design.review.preflightValidUntil') }}</span>
        <time :datetime="props.specification.preflight.expires_at">{{ formatExpiration(props.specification.preflight.expires_at) }}</time>
      </p>

      <div class="review-notification">
        <NFormItem
          :label="$t('design.review.notificationEmail')"
          :show-feedback="false"
        >
          <NInput
            :value="props.notificationEmail"
            :input-props="{ type: 'email' }"
            :disabled="props.busyAction === 'submitting'"
            clearable
            :placeholder="$t('design.review.notificationPlaceholder')"
            @update:value="emit('updateNotificationEmail', $event)"
          />
        </NFormItem>
        <p class="review-notification__privacy">
          <span>{{ $t('publicPages.notificationPrivacy') }}</span>
          <a
            href="/privacy"
            target="_blank"
            rel="noopener noreferrer"
          >{{ $t('publicPages.navigation.privacy') }}</a>
        </p>
      </div>
    </template>

    <NAlert
      v-if="props.saveStatus === 'failed'"
      type="error"
    >
      {{ $t('design.review.saveRequired') }}
    </NAlert>
    <NAlert
      v-if="props.errorCode"
      type="error"
    >
      {{ $t('design.errorWithCode', { code: props.errorCode }) }}
    </NAlert>

    <footer class="step-actions step-actions--split">
      <NButton
        secondary
        size="large"
        :disabled="props.busyAction === 'submitting'"
        @click="emit('back')"
      >
        {{ $t('design.actions.back') }}
      </NButton>
      <div class="submit-copy">
        <span>{{ $t('design.review.submitNote') }}</span>
        <NButton
          type="primary"
          size="large"
          :loading="props.busyAction === 'submitting'"
          :disabled="!props.canSubmit"
          @click="emit('submit')"
        >
          {{ $t('design.actions.submitTask') }}
        </NButton>
      </div>
    </footer>
  </section>
</template>

<style scoped src="./step-panel.css" />
