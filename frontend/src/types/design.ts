import type { components } from '@/api/generated/contract'
import type { GeneResolveResponse } from '@/services/genes'

export type Species = components['schemas']['Species']
export type Assembly = components['schemas']['Assembly']
export type CrisprMode = components['schemas']['CrisprMode']
export type ExpressionDataSource = components['schemas']['ExpressionDataSource']
export type TssPolicy = components['schemas']['TssPolicy']
export type TranscriptPolicy = components['schemas']['TranscriptPolicy']
export type { GeneResolveResponse }
export type DesignPreflightResponse = components['schemas']['DesignPreflightResponse']
export type DesignSpecification = components['schemas']['DesignSpecification']
export type SkippedTarget = components['schemas']['SkippedTarget']

export type DesignStep = 'experiment' | 'targets' | 'strategy' | 'review'
export type SaveStatus = 'idle' | 'saving' | 'saved' | 'failed'
export type BusyAction = 'example' | 'resolving' | 'preflight' | 'submitting' | null

export interface ExperimentDraft {
  projectName: string
  species: Species
  assembly: Assembly
  mode: CrisprMode
  guidesPerGene: number
}

export interface StrategyDraft {
  contextId: string
  contextLabel: string
  cellType: string
  dataSource: ExpressionDataSource
  matchedSampleIds: string
  tssPolicy: TssPolicy
  allowTssFallback: boolean
  includeAlternativeTss: boolean
  customTssBed: string
  minimumTpm: number
  minimumDetectionFraction: number
  transcriptPolicy: TranscriptPolicy
  avoidLastExon: boolean
}

export interface PersistedDesignDraft {
  schemaVersion: 1
  id: string
  experiment: ExperimentDraft
  targetText: string
  resolution: GeneResolveResponse | null
  strategy: StrategyDraft
  preflight: DesignPreflightResponse | null
  notificationEmail: string
  acknowledgedWarnings: string[]
  idempotencyKey: string
  updatedAt: string
}
