import type { DeepReadonly } from 'vue'
import { useI18n } from 'vue-i18n'
import type { DesignPreflightResponse } from '@/types/design'

type Target = DeepReadonly<DesignPreflightResponse['targets'][number]>

export function usePreflightReasons() {
  const { t, te } = useI18n()
  const identityKey = 'design.strategy.identityConflict'
  function fallbackCause(target: Target): string {
    if (target.fallback_reason === 'FANTOM_IDENTITY_AMBIGUOUS' && target.identity_conflicts?.length) {
      return target.identity_conflicts.map(group => t(`${identityKey}.reasons.${group.reason}`)).join(' · ')
    }
    const key = `design.strategy.fallbackReasons.${target.fallback_reason}`
    return te(key) ? t(key) : (target.fallback_reason ?? '')
  }
  function targetReason(target: Target): string {
    if (target.issue_code === 'FANTOM_IDENTITY_AMBIGUOUS' && target.identity_conflicts?.length) {
      return target.identity_conflicts.map(group => t(`${identityKey}.reasons.${group.reason}`)).join(' · ')
    }
    if (target.issue_code) {
      const key = `design.strategy.findings.${target.issue_code}.title`
      return te(key) ? t(key) : target.issue_code
    }
    if (target.readiness === 'blocked') return t('design.strategy.blockedReasonMissing')
    if (target.fallback_reason) {
      return t('tss.fallbackUsed', { reason: fallbackCause(target) })
    }
    return '—'
  }

  function targetDetail(target: Target): string {
    const conclusion = target.fallback_reason
      ? target.readiness === 'ready' ? t('tss.genericWarning') : t('tss.fallbackFailed', { reason: fallbackCause(target) })
      : t(`${identityKey}.help`)
    if (target.identity_conflicts?.length) {
      const groups = target.identity_conflicts.map(group => {
        const lines = [t(`${identityKey}.group`, {
          reason: t(`${identityKey}.reasons.${group.reason}`), count: group.peak_count,
        })]
        for (const example of group.examples) {
          const position = example.position_0based == null ? '—' : example.position_0based + 1
          const location = `${example.assembly ?? '—'} ${example.chrom ?? '—'}:${position} (${example.strand ?? '—'})`
          lines.push(t(`${identityKey}.peak`, { id: example.peak_id }))
          lines.push(t(`${identityKey}.location`, { location }))
          for (const gene of example.genes) {
            const methods = gene.matched_by.map(method => {
              const key = `${identityKey}.methods.${method}`
              return te(key) ? t(key) : method
            }).join(' / ')
            lines.push(t(`${identityKey}.gene`, {
              symbol: gene.gene_symbol, id: gene.gene_id,
              location: `${gene.chrom} (${gene.strand})`, methods,
            }))
          }
          if (example.total_genes > example.genes.length) {
            lines.push(t(`${identityKey}.moreGenes`, { count: example.total_genes - example.genes.length }))
          }
        }
        if (group.examples.length && group.peak_count > group.examples.length) {
          lines.push(t(`${identityKey}.morePeaks`, { count: group.peak_count - group.examples.length }))
        }
        return lines.join('\n')
      })
      return [targetReason(target), ...groups, conclusion].join('\n\n')
    }
    if (target.readiness === 'ready' && target.fallback_reason) return `${targetReason(target)}\n\n${conclusion}`
    if (!target.issue_code) return t('design.strategy.blockedReasonMissingHelp')
    const key = `design.strategy.findings.${target.issue_code}.description`
    const description = te(key) ? `${targetReason(target)}: ${t(key)}` : targetReason(target)
    return target.fallback_reason ? `${description}\n\n${conclusion}` : description
  }
  return { targetReason, targetDetail }
}
