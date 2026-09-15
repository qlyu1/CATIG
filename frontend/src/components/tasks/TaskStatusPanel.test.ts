import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import type { DesignTaskSnapshot } from '@/services/tasks'
import TaskStatusPanel from './TaskStatusPanel.vue'

function task(status: DesignTaskSnapshot['status']): DesignTaskSnapshot {
  return {
    id: 'tsk_test',
    status,
    stage: status === 'queued' ? null : 'off_target',
    progress: status === 'queued' ? 0 : 0.7,
    project_name: 'MYH7 design',
    species: 'human',
    assembly: 'GRCh38',
    mode: 'CRISPRi',
    target_count: 1,
    algorithm_profile_id: 'crispri-default',
    algorithm_profile_version: '1.0.0',
    reference_release_id: 'human-grch38-v1',
    created_at: '2026-09-03T00:00:00Z',
    updated_at: '2026-09-03T00:01:00Z',
  }
}

function mountPanel(status: DesignTaskSnapshot['status']) {
  const translations: Record<string, string> = {
    'task.cancel.action': 'Cancel task',
    'task.cancel.confirm': 'Cancel this task?',
    'task.cancel.confirmAction': 'Confirm cancellation',
    'task.cancel.keepAction': 'Keep running',
    'task.cancel.pending': 'Cancellation requested. The Worker is stopping safely.',
    'task.retry.action': 'Run again',
    'task.retry.confirm': 'Run this task again?',
    'task.retry.confirmAction': 'Confirm run',
    'task.retry.keepAction': 'Keep as is',
  }

  return mount(TaskStatusPanel, {
    attachTo: document.body,
    props: {
      task: task(status),
      locale: 'en-US',
      refreshing: false,
      cancellationRequesting: false,
      accessLinkCopyState: 'idle',
    },
    global: {
      mocks: {
        $t: (key: string) => translations[key] ?? key,
      },
    },
  })
}

describe('TaskStatusPanel cancellation', () => {
  it('uses a compact completed header with the access action and no duplicate result or configuration blocks', async () => {
    const wrapper = mountPanel('completed')
    expect(wrapper.classes()).toContain('task-panel--completed')
    expect(wrapper.find('.status-summary').exists()).toBe(false)
    expect(wrapper.find('.task-snapshot').exists()).toBe(false)
    expect(wrapper.find('footer').exists()).toBe(false)
    await wrapper.get('.task-heading [data-testid="copy-task-access-link"]').trigger('click')
    expect(wrapper.emitted('copyAccessLink')).toHaveLength(1)
    await wrapper.setProps({ accessLinkCopyState: 'copied' })
    expect(wrapper.get('[data-testid="copy-task-access-link"]').text()).toBe('task.accessLink.copied')
    wrapper.unmount()
  })
  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('separates the task overview from work details without a duplicated stage track', () => {
    const wrapper = mountPanel('running')
    expect(wrapper.text()).toContain('task.work.overview')
    expect(wrapper.text()).toContain('task.stage.off_target')
    expect(wrapper.text()).not.toContain('task.stage.target_region')
    expect(wrapper.text()).not.toContain('task.stage.filtering_scoring')
    expect(wrapper.find('.stage-track').exists()).toBe(false)
    expect(wrapper.find('.overall-ring').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('70%')
    wrapper.unmount()
  })

  it('moves the overview highlight with execution and removes it when stopped', async () => {
    const wrapper = mountPanel('running')
    const details: NonNullable<DesignTaskSnapshot['progress_details']> = {
      phase: 'candidates', genes_total: 32, genes_processed: 12, skipped_genes: 0,
      candidate_count: 100, round_number: 0, round_sequences: 0, assessed_sequences: 0,
      selected_guides: 0,
    }
    expect(wrapper.find('.overall-stage--active').exists()).toBe(true)
    for (const [phase, key] of [
      ['candidates', 'candidateGenes'], ['searching', 'scoredGenes'], ['finalizing', 'finalizedGenes'],
    ] as const) {
      await wrapper.setProps({ task: { ...task('running'), progress_details: { ...details, phase } } })
      expect(wrapper.findAll('.overall-counts__active')).toHaveLength(1)
      expect(wrapper.get('.overall-counts__active').attributes('data-metric')).toBe(key)
      expect(wrapper.get('.overall-counts__active').attributes('aria-current')).toBe('step')
      expect(wrapper.get('.overall-counts__active').find('.n-tag').exists()).toBe(false)
      expect(wrapper.get('.overall-counts__active dt').text()).toContain(`task.work.${key}`)
      if (key !== 'scoredGenes') {
        expect(wrapper.get('.overall-counts__active dd small').text()).toBe(`task.work.metricCount.${key}`)
        expect(wrapper.get('.overall-counts__active .metric-value').text()).toContain('task.work.geneUnit')
      }
    }
    await wrapper.setProps({ task: { ...task('running'), stage: 'artifacts', progress_details: { ...details, phase: 'writing' } } })
    expect(wrapper.find('.overall-counts__active').exists()).toBe(false)
    expect(wrapper.find('.overall-stage--active').exists()).toBe(true)
    for (const status of ['queued', 'cancelling', 'cancelled', 'failed', 'interrupted', 'completed'] as const) {
      await wrapper.setProps({ task: { ...task(status), progress_details: details } })
      expect(wrapper.find('.overall-counts__active').exists()).toBe(false)
      expect(wrapper.find('.overall-stage--active').exists()).toBe(false)
    }
    wrapper.unmount()
  })

  it.each(['running', 'queued', 'failed', 'completed', 'cancelled'] as const)(
    'shows the server update timestamp outside the immutable configuration when %s', async (status) => {
      const wrapper = mountPanel(status)
      expect(wrapper.findAll('.task-update')).toHaveLength(1)
      expect(wrapper.find('.task-snapshot time').exists()).toBe(false)
      expect(wrapper.get('.task-update time').attributes('datetime')).toBe(task(status).updated_at)
      if (['running', 'queued', 'failed'].includes(status)) {
        expect(wrapper.find('.progress-section .task-update').exists()).toBe(true)
      }
      const updated = '2026-09-03T00:01:12Z'
      await wrapper.setProps({ task: { ...task(status), updated_at: updated } })
      expect(wrapper.get('.task-update time').attributes('datetime')).toBe(updated)
      expect(wrapper.get('.task-update time').text()).toBe(new Intl.DateTimeFormat('en-US', {
        dateStyle: 'short', timeStyle: 'medium',
      }).format(new Date(updated)))
      wrapper.unmount()
    },
  )

  it.each(['queued', 'running'] as const)(
    'requires confirmation before cancelling a %s task',
    async (status) => {
      const wrapper = mountPanel(status)

      expect(wrapper.text()).toContain('Cancel task')
      expect(wrapper.emitted('requestCancellation')).toBeUndefined()

      const cancelButton = wrapper
        .findAll('button')
        .find((button) => button.text().includes('Cancel task'))
      expect(cancelButton).toBeDefined()
      await cancelButton!.trigger('click')
      await nextTick()

      expect(document.body.textContent).toContain('Cancel this task?')
      const confirmButton = [...document.body.querySelectorAll('button')].find((button) =>
        button.textContent?.includes('Confirm cancellation'),
      )
      expect(confirmButton).toBeDefined()
      confirmButton!.click()
      await nextTick()

      expect(wrapper.emitted('requestCancellation')).toHaveLength(1)
    },
  )

  it('replaces the cancel action with an announced safe-stop status', () => {
    const wrapper = mountPanel('cancelling')

    expect(wrapper.text()).not.toContain('Cancel task')
    expect(wrapper.get('[role="status"]').text()).toContain('Worker is stopping safely')
  })

  it.each(['completed', 'failed', 'cancelled', 'interrupted'] as const)(
    'does not offer cancellation for terminal status %s',
    (status) => {
      const wrapper = mountPanel(status)

      expect(wrapper.text()).not.toContain('Cancel task')
      expect(wrapper.find('[data-testid="confirm-cancel"]').exists()).toBe(false)
    },
  )

  it.each(['failed', 'interrupted'] as const)('offers a confirmation before retrying a %s task', async (status) => {
    const wrapper = mountPanel(status)

    const retryButton = wrapper
      .findAll('button')
      .find((button) => button.text().includes('Run again'))
    expect(retryButton).toBeDefined()
    await retryButton!.trigger('click')
    await nextTick()

    const confirmButton = [...document.body.querySelectorAll('button')].find((button) =>
      button.textContent?.includes('Confirm run'),
    )
    expect(confirmButton).toBeDefined()
    confirmButton!.click()
    await nextTick()

    expect(wrapper.emitted('requestRetry')).toHaveLength(1)
  })

  it('does not describe a cancelled queued task as waiting for a Worker', () => {
    const wrapper = mountPanel('cancelled')

    expect(wrapper.text()).not.toContain('task.waiting')
    expect(wrapper.find('[role="progressbar"]').exists()).toBe(false)
  })

  it('exposes an explicit task access link action', async () => {
    const wrapper = mountPanel('completed')

    await wrapper.get('[data-testid="copy-task-access-link"]').trigger('click')

    expect(wrapper.emitted('copyAccessLink')).toHaveLength(1)
  })

  it('shows a failure diagnostic instead of only the terminal status', () => {
    const wrapper = mount(TaskStatusPanel, {
      props: {
        task: {
          ...task('failed'),
          error_code: 'DESIGN_PIPELINE_FAILED',
          error_message: 'The scientific design pipeline did not complete successfully',
          diagnostic_id: 'diag_test',
        },
        diagnostic: {
          task_id: 'tsk_test',
          status: 'failed',
          stage: 'candidate_generation',
          error_code: 'DESIGN_PIPELINE_FAILED',
          error_message: 'The scientific design pipeline did not complete successfully',
          diagnostic_id: 'diag_test',
          log: 'runner exited with code 1',
          log_truncated: false,
        },
        locale: 'en-US',
        refreshing: false,
        cancellationRequesting: false,
        accessLinkCopyState: 'idle',
      },
      global: {
        mocks: {
          $t: (key: string) =>
            ({
              'task.failure.eyebrow': 'Task diagnostic',
              'task.failure.title': 'The task did not complete',
              'task.failure.stage': 'Failed stage',
              'task.failure.code': 'Error code',
              'task.failure.message': 'Processing summary',
              'task.failure.technicalDetails': 'View technical diagnostic',
              'task.failure.reference': 'Diagnostic ID: {id}',
              'task.stage.candidate_generation': 'Candidate generation',
            })[key] ?? key,
        },
      },
    })

    expect(wrapper.get('[data-testid="task-failure-details"]').text()).toContain('DESIGN_PIPELINE_FAILED')
    expect(wrapper.get('[data-testid="task-failure-details"]').text()).toContain('Candidate generation')
    expect(wrapper.get('[data-testid="task-failure-details"]').text()).toContain('runner exited with code 1')
  })
})
