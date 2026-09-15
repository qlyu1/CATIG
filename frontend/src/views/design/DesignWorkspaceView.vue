<script setup lang="ts">
import { NAlert, NButton, NSpin } from 'naive-ui'
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import DesignStepRail from '@/components/design/DesignStepRail.vue'
import ExperimentStep from '@/components/design/ExperimentStep.vue'
import ReviewStep from '@/components/design/ReviewStep.vue'
import StrategyStep from '@/components/design/StrategyStep.vue'
import TargetsStep from '@/components/design/TargetsStep.vue'
import { useDesignWorkspace } from '@/composables/useDesignWorkspace'
import type { DesignStep } from '@/types/design'

const { t } = useI18n()
const workspace = useDesignWorkspace()

const steps = computed(() => [
  { id: 'experiment' as const, label: t('design.steps.experiment'), detail: t('design.steps.experimentDetail') },
  { id: 'targets' as const, label: t('design.steps.targets'), detail: t('design.steps.targetsDetail') },
  { id: 'strategy' as const, label: t('design.steps.strategy'), detail: t('design.steps.strategyDetail') },
  { id: 'review' as const, label: t('design.steps.review'), detail: t('design.steps.reviewDetail') },
])

onMounted(() => workspace.initialize())

function go(step: DesignStep): void {
  void workspace.goToStep(step)
}
</script>

<template>
  <div class="design-page page-width">
    <div
      v-if="workspace.loading.value"
      class="workspace-loading"
    >
      <NSpin size="large" />
      <p>{{ t('design.loading') }}</p>
    </div>

    <NAlert
      v-else-if="!workspace.initialized.value"
      type="error"
      class="workspace-error"
    >
      <p>
        {{
          workspace.errorCode.value === 'API_UNAVAILABLE'
            ? t('design.serviceUnavailable')
            : t('design.errorWithCode', {
              code: workspace.errorCode.value ?? 'INITIALIZATION_FAILED',
            })
        }}
      </p>
      <NButton
        type="primary"
        @click="workspace.initialize"
      >
        {{ t('design.retryInitialization') }}
      </NButton>
    </NAlert>

    <div
      v-else
      class="workspace-grid"
    >
      <DesignStepRail
        :steps="steps"
        :current="workspace.currentStep.value"
        :max-unlocked="workspace.maxUnlockedStep.value"
        :save-status="workspace.saveStatus.value"
        @select="go"
      />

      <ExperimentStep
        v-if="workspace.currentStep.value === 'experiment'"
        :model="workspace.draft.experiment"
        :capabilities="workspace.capabilities.value"
        :ready="workspace.experimentReady.value"
        :busy-action="workspace.busyAction.value"
        :has-draft-content="workspace.hasDraftContent.value"
        @update="workspace.updateExperiment"
        @load-example="workspace.loadExample"
        @continue="go('targets')"
      />

      <TargetsStep
        v-else-if="workspace.currentStep.value === 'targets'"
        :target-text="workspace.draft.targetText"
        :resolution="workspace.resolution.value"
        :uploaded-file="workspace.uploadedFile.value"
        :resolution-progress="workspace.resolutionProgress.value"
        :input-count="workspace.normalizedTargetInputs.value.length"
        :ready="workspace.targetsReady.value"
        :has-unsubmitted-targets="workspace.hasUnsubmittedTargets.value"
        :busy-action="workspace.busyAction.value"
        :error-code="workspace.errorCode.value"
        @update-text="workspace.updateTargetText"
        @resolve="workspace.resolveTargets()"
        @upload="workspace.uploadTargets"
        @cancel="workspace.cancelResolution"
        @retry="workspace.retryTargets"
        @resume="workspace.resumeTargets"
        @clear="workspace.clearTargets"
        @back="go('experiment')"
        @continue="go('strategy')"
      />

      <StrategyStep
        v-else-if="workspace.currentStep.value === 'strategy'"
        :model="workspace.draft.strategy"
        :mode="workspace.draft.experiment.mode"
        :species="workspace.draft.experiment.species"
        :preflight="workspace.draft.preflight"
        :warnings-acknowledged="workspace.warningsAcknowledged.value"
        :ready="workspace.preflightReady.value"
        :target-count="workspace.resolvedTargets.value.length"
        :busy-action="workspace.busyAction.value"
        :error-code="workspace.errorCode.value"
        @update="workspace.updateStrategy"
        @run-preflight="workspace.runPreflight"
        @acknowledge="workspace.acknowledgeWarnings"
        @back="go('targets')"
        @continue="go('review')"
      />

      <ReviewStep
        v-else
        :specification="workspace.specification.value"
        :preflight="workspace.draft.preflight"
        :context-label="workspace.draft.strategy.contextLabel"
        :save-status="workspace.saveStatus.value"
        :busy-action="workspace.busyAction.value"
        :error-code="workspace.errorCode.value"
        :can-submit="workspace.canSubmit.value"
        :notification-email="workspace.draft.notificationEmail"
        @back="go('strategy')"
        @update-notification-email="workspace.updateNotificationEmail"
        @submit="workspace.submit"
      />
    </div>
  </div>
</template>

<style scoped>
.design-page { padding-block: clamp(1.5rem, 4vw, 3.5rem) 5rem; }
.workspace-grid { display: grid; grid-template-columns: minmax(15rem, 19rem) minmax(0, 1fr); gap: clamp(1rem, 3vw, 2.25rem); align-items: start; }
.workspace-loading { display: grid; place-items: center; min-height: 55vh; color: var(--text-muted); }
.workspace-loading p { margin-top: 1rem; }
.workspace-error { max-width: 48rem; margin: 4rem auto; }
.workspace-error p { margin: 0 0 1rem; }

@media (max-width: 900px) {
  .workspace-grid { grid-template-columns: minmax(0, 1fr); }
}
</style>
