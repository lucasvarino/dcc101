<script setup lang="ts">
import { Primitive } from 'reka-ui'
import { cva } from 'class-variance-authority'

const props = withDefaults(defineProps<{
  variant?: 'primary' | 'outline' | 'ghost' | 'danger'
  asChild?: boolean
  type?: 'button' | 'submit' | 'reset'
}>(), { variant: 'primary', asChild: false, type: 'button' })

const styles = cva('button', { variants: { variant: {
  primary: 'button-primary', outline: 'button-outline', ghost: 'button-ghost', danger: 'button-danger',
} } })
</script>

<template>
  <Primitive as="button" :as-child="props.asChild" :type="props.asChild ? undefined : props.type" :class="styles({ variant })">
    <slot />
  </Primitive>
</template>
