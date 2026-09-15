import type { GlobalThemeOverrides } from 'naive-ui'

const sharedThemeOverrides: GlobalThemeOverrides = {
  common: {
    borderRadius: 'var(--radius-control)',
    borderRadiusSmall: 'var(--radius-control-small)',
    fontFamily: 'var(--font-sans)',
    fontFamilyMono: 'var(--font-mono)',
  },
  Alert: {
    borderRadius: 'var(--radius-card)',
    closeBorderRadius: 'var(--radius-control)',
  },
  Button: {
    borderRadiusTiny: 'var(--radius-control-small)',
    borderRadiusSmall: 'var(--radius-control-small)',
    borderRadiusMedium: 'var(--radius-control)',
    borderRadiusLarge: '10px',
  },
  Card: {
    borderRadius: 'var(--radius-card)',
    closeBorderRadius: 'var(--radius-control)',
  },
  Dialog: {
    borderRadius: 'var(--radius-card)',
    closeBorderRadius: 'var(--radius-control)',
  },
  Dropdown: {
    borderRadius: 'var(--radius-card)',
  },
  Input: {
    borderRadius: 'var(--radius-control)',
  },
  Message: {
    borderRadius: 'var(--radius-card)',
  },
  Notification: {
    borderRadius: 'var(--radius-card)',
  },
  Popover: {
    borderRadius: 'var(--radius-card)',
  },
  Tag: {
    borderRadius: 'var(--radius-control)',
  },
}

export const lightThemeOverrides: GlobalThemeOverrides = {
  ...sharedThemeOverrides,
  common: {
    ...sharedThemeOverrides.common,
    primaryColor: '#167a55',
    primaryColorHover: '#218b65',
    primaryColorPressed: '#106846',
    primaryColorSuppl: '#218b65',
  },
}

export const darkThemeOverrides: GlobalThemeOverrides = {
  ...sharedThemeOverrides,
  common: {
    ...sharedThemeOverrides.common,
    primaryColor: '#258a60',
    primaryColorHover: '#2e9b6c',
    primaryColorPressed: '#1d704d',
    primaryColorSuppl: '#2e9b6c',
  },
}
