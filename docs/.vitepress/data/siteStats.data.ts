import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export interface SiteStats {
  totalDocs: number
  learnDocs: number
  labCount: number
  playbookDocs: number
  totalCharsWan: string
  totalLines: number
  diagramCount: number
  adrCount: number
  updatedDate: string
}

declare const data: SiteStats
export { data }

const docsRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const repoRoot = path.resolve(docsRoot, '..')

function walkMarkdown(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('.') || entry.name === 'superpowers' || entry.name === 'node_modules') {
      continue
    }
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) {
      walkMarkdown(full, out)
    } else if (entry.isFile() && entry.name.endsWith('.md')) {
      out.push(full)
    }
  }
  return out
}

export default {
  load(): SiteStats {
    const files = walkMarkdown(docsRoot)
    let totalChars = 0
    let totalLines = 0
    let learnDocs = 0
    let playbookDocs = 0
    let adrCount = 0

    for (const file of files) {
      const rel = path.relative(docsRoot, file).replace(/\\/g, '/')
      const txt = fs.readFileSync(file, 'utf-8')
      totalChars += txt.replace(/\s+/g, '').length
      totalLines += txt.split('\n').length

      if (rel.startsWith('learn/') && rel !== 'learn/index.md') {
        learnDocs += 1
      }
      if (rel.startsWith('interview/')) {
        playbookDocs += 1
      }
      if (rel.startsWith('adr/') && rel !== 'adr/index.md') {
        adrCount += 1
      }
    }

    const labsDir = path.join(repoRoot, 'labs')
    let labCount = 0
    if (fs.existsSync(labsDir)) {
      labCount = fs
        .readdirSync(labsDir, { withFileTypes: true })
        .filter((d) => d.isDirectory() && /^lab\d+/.test(d.name)).length
    }

    const diagramsDir = path.join(docsRoot, 'public', 'diagrams')
    let diagramCount = 0
    if (fs.existsSync(diagramsDir)) {
      diagramCount = fs.readdirSync(diagramsDir).filter((f) => f.endsWith('.svg')).length
    }

    return {
      totalDocs: files.length,
      learnDocs,
      labCount,
      playbookDocs,
      totalCharsWan: `${Math.round(totalChars / 10000)}`,
      totalLines,
      diagramCount,
      adrCount,
      updatedDate: new Date().toISOString().slice(0, 10)
    }
  }
}
