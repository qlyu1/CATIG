<script setup lang="ts">
import { computed } from 'vue'
import { NTag, useThemeVars } from 'naive-ui'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ source: string }>()
const { t, te } = useI18n()
const theme = useThemeVars()
// Source colors are categorical, not success/error severity indicators.
const palette: Record<string, string> = {
  fantom5: '#16865a', mane_select: '#2f6fc0', refseq_select: '#008a99',
  gencode_canonical: '#9460b5', ensembl_canonical: '#b07816', user_defined: '#64748b', gencode: '#9460b5',
}
const color = computed(() => {
  const accent = palette[props.source] ?? '#64748b'
  return {
    color: `color-mix(in srgb, ${accent} 12%, transparent)`,
    textColor: `color-mix(in srgb, ${accent} 75%, ${theme.value.textColor1})`,
  }
})
const label = computed(() => te(`tss.sources.${props.source}`) ? t(`tss.sources.${props.source}`) : props.source)
</script>

<template>
  <NTag
    size="small"
    :bordered="false"
    :color="color"
  >
    {{ label }}
  </NTag>
</template>
