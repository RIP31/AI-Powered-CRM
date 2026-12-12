import type { Role } from '@/api/types'

/** Mirrors the backend permission map (app/core/permissions.py). The server still enforces it. */
export const can = {
  deleteRecords: (role?: Role) => role === 'admin' || role === 'manager',
  reassign: (role?: Role) => role === 'admin' || role === 'manager',
  manageUsers: (role?: Role) => role === 'admin',
  managePipelines: (role?: Role) => role === 'admin',
  importData: (role?: Role) => role === 'admin' || role === 'manager',
  manageScoring: (role?: Role) => role === 'admin',
  viewTeamReports: (role?: Role) => role === 'admin' || role === 'manager',
}
