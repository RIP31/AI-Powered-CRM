import type { components } from './schema'

type S = components['schemas']

export type User = S['UserOut']
export type Role = S['Role']
export type Team = S['TeamOut']
export type Invitation = S['InvitationOut']
export type InvitationCreated = S['InvitationCreated']
export type Account = S['AccountOut']
export type AccountCreate = S['AccountCreate']
export type Contact = S['ContactOut']
export type ContactCreate = S['ContactCreate']
export type Lead = S['LeadOut']
export type LeadCreate = S['LeadCreate']
export type LeadStatus = S['LeadStatus']
export type LeadSource = S['LeadSource']
export type LeadConvert = S['LeadConvert']
export type Priority = S['Priority']
export type Deal = S['DealOut']
export type DealCreate = S['DealCreate']
export type DealStatus = S['DealStatus']
export type Pipeline = S['PipelineOut']
export type Stage = S['StageOut']
export type PipelineBoard = S['PipelineBoard']
export type StageHistory = S['StageHistoryOut']
export type Activity = S['ActivityOut']
export type ActivityCreate = S['ActivityCreate']
export type ActivityType = S['ActivityType']
export type Task = S['TaskOut']
export type TaskCreate = S['TaskCreate']
export type TaskStatus = S['TaskStatus']
export type Notification = S['NotificationOut']

export interface Page<T> {
  items: T[]
  total: number
  limit: number
  offset: number
}

export const LEAD_STATUSES: LeadStatus[] = [
  'new',
  'contacted',
  'qualified',
  'unqualified',
  'converted',
]
export const LEAD_SOURCES: LeadSource[] = [
  'website',
  'referral',
  'event',
  'cold_call',
  'email_campaign',
  'social',
  'partner',
  'other',
]
export const PRIORITIES: Priority[] = ['low', 'medium', 'high']
export const ACTIVITY_TYPES: ActivityType[] = ['call', 'email', 'meeting', 'note']
export const ROLES: Role[] = ['admin', 'manager', 'sales_rep']

export type ScoreFactor = S['ScoreFactor']
export type ModelCard = S['ModelCard']
export type ImportReport = S['ImportReportOut']
export type EmailDraft = S['EmailDraftOut']
export type EmailDraftRequest = S['EmailDraftRequest']
export type AIStatus = S['AIStatus']
export type ScoreBand = NonNullable<Lead['score_band']>

export type ReportSummary = S['Summary']
export type SummaryFigures = S['SummaryFigures']
export type RevenueReport = S['RevenueReport']
export type FunnelReport = S['FunnelReport']
export type SourceReport = S['SourceReport']
export type RepReport = S['RepReport']
export type ForecastReport = S['ForecastReport']
export type ForecastBucket = S['ForecastBucket']
