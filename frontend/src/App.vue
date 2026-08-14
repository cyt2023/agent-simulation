<script setup>
import { nextTick, onBeforeUnmount, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import LanguageToggle from './study1/components/LanguageToggle.vue'
import { setStudy1Locale, study1Locale, translateStudy1Text } from './study1/i18n.js'

const route = useRoute()
const originals = new WeakMap()
let observer = null
const translatedAttributes = ['placeholder', 'title', 'aria-label']

function remember(node, key, value) {
  const record = originals.get(node) || {}
  if (!(key in record)) record[key] = value
  originals.set(node, record)
  return record[key]
}

function translateNode(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    const record = originals.get(node) || {}
    const current = node.nodeValue || ''
    if (!('text' in record) || ('renderedText' in record && current !== record.renderedText)) {
      record.text = current
      originals.set(node, record)
    }
    const original = record.text
    const next = translateStudy1Text(original)
    record.renderedText = next
    if (node.nodeValue !== next) node.nodeValue = next
    return
  }
  if (node.nodeType !== Node.ELEMENT_NODE) return
  for (const attribute of translatedAttributes) {
    if (!node.hasAttribute(attribute)) continue
    const record = originals.get(node) || {}
    const current = node.getAttribute(attribute) || ''
    const renderedKey = `rendered:${attribute}`
    if (!(attribute in record) || (renderedKey in record && current !== record[renderedKey])) {
      record[attribute] = current
      originals.set(node, record)
    }
    const original = record[attribute]
    const next = translateStudy1Text(original)
    record[renderedKey] = next
    if (node.getAttribute(attribute) !== next) node.setAttribute(attribute, next)
  }
  for (const child of node.childNodes) translateNode(child)
}

function translatePage() {
  setStudy1Locale(study1Locale.value)
  if (document.body) translateNode(document.body)
}

onMounted(() => {
  translatePage()
  observer = new MutationObserver(records => {
    for (const record of records) {
      for (const node of record.addedNodes) translateNode(node)
      if (record.type === 'characterData') translateNode(record.target)
      if (record.type === 'attributes') translateNode(record.target)
    }
  })
  observer.observe(document.body, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: translatedAttributes,
  })
})

watch(study1Locale, () => nextTick(translatePage))
watch(() => route.fullPath, () => nextTick(translatePage))
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <LanguageToggle />
  <router-view />
</template>

<style scoped>
</style>
