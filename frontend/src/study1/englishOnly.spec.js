import { readdirSync, readFileSync } from 'node:fs'
import { dirname, extname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, it } from 'vitest'

const ROOT = dirname(fileURLToPath(import.meta.url))
const INVALID_DISPLAY_PATTERN = /\ufffd|(?:Ã|Â|â€|鈥|榛|楹|锟)/u

function sourceFiles(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const path = join(directory, entry.name)
    if (entry.isDirectory()) return sourceFiles(path)
    const isApplicationSource = ['.js', '.vue'].includes(extname(entry.name))
      && !entry.name.endsWith('.spec.js')
    return isApplicationSource ? [path] : []
  })
}

it('contains clean UTF-8 display copy in the bilingual Study 1 source tree', () => {
  const offenders = sourceFiles(ROOT).filter(path => (
    INVALID_DISPLAY_PATTERN.test(readFileSync(path, 'utf8'))
  ))
  expect(offenders).toEqual([])
})
