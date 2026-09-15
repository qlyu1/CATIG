import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

export function useAdminFormatters() {
  const { locale } = useI18n()

  const dateFormatter = computed(
    () =>
      new Intl.DateTimeFormat(locale.value, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      }),
  )

  function formatDate(value: string | null): string {
    return value ? dateFormatter.value.format(new Date(value)) : '—'
  }

  function formatBytes(value: number): string {
    if (value < 1024) return `${value} B`
    const units = ['KB', 'MB', 'GB', 'TB']
    let amount = value / 1024
    let index = 0
    while (amount >= 1024 && index < units.length - 1) {
      amount /= 1024
      index += 1
    }
    return `${amount.toFixed(amount >= 10 ? 1 : 2)} ${units[index]}`
  }

  return { formatDate, formatBytes }
}
