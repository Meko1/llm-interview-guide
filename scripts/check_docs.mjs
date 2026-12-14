#!/usr/bin/env node
/**
 * Automated documentation quality gate for LLMGuide.
 * Checks:
 *   1. Declarative curriculum.json schema & route integrity
 *   2. Internal Markdown links resolve to real pages/assets (no silent dead links)
 *   3. Frontmatter & KaTeX safety on docs/learn/, docs/labs/, and all mounted stageId docs
 *   4. Config links & dynamic curriculum routes cover every published page (no silent orphans)
 *   5. URL manifest regression guard (scripts/url-manifest.json)
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const docsRoot = path.join(repoRoot, 'docs')
const manifestPath = path.join(repoRoot, 'scripts', 'url-manifest.json')
const configPath = path.join(docsRoot, '.vitepress', 'config.mts')
const curriculumPath = path.join(docsRoot, 'learn', 'curriculum.json')

const updateManifest = process.argv.includes('--update-manifest')

function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name.startsWith('.') || entry.name === 'superpowers' || entry.name === 'node_modules' || entry.name === 'public') {
      continue
    }
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) walk(full, out)
    else if (entry.isFile() && entry.name.endsWith('.md')) out.push(full)
  }
  return out
}

function toRoute(file) {
  const rel = path.relative(docsRoot, file).replace(/\\/g, '/')
  if (rel === 'index.md') return '/'
  if (rel.endsWith('/index.md')) return '/' + rel.slice(0, -'index.md'.length)
  return '/' + rel.slice(0, -3)
}

function parseFrontmatter(text) {
  const m = text.match(/^---\r?\n([\s\S]*?)\r?\n---/)
  if (!m) return null
  const fm = {}
  for (const line of m[1].split(/\r?\n/)) {
    const kv = line.match(/^([A-Za-z0-9_]+):\s*(.*)$/)
    if (kv) {
      let v = kv[2].trim()
      if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
        v = v.slice(1, -1)
      }
      fm[kv[1]] = v
    }
  }
  return fm
}

function stripCodeBlocks(text) {
  return text
    .replace(/```[\s\S]*?```/g, '')
    .replace(/`[^`\n]*`/g, '')
}

const files = walk(docsRoot).sort()
const routes = new Set()
const routeAliases = new Set()

for (const file of files) {
  const r = toRoute(file)
  routes.add(r)
  routeAliases.add(r)
  if (r.endsWith('/') && r.length > 1) {
    routeAliases.add(r.slice(0, -1))
    routeAliases.add(r + 'index')
  }
}

const errors = []
const warnings = []

// 1. Validate declarative curriculum.json
let validStageIds = new Set()
let curriculumDirs = []
if (!fs.existsSync(curriculumPath)) {
  errors.push('Missing docs/learn/curriculum.json')
} else {
  const cur = JSON.parse(fs.readFileSync(curriculumPath, 'utf-8'))
  if (!Array.isArray(cur.stages) || cur.stages.length === 0) {
    errors.push('docs/learn/curriculum.json must define at least one stage')
  } else {
    for (const st of cur.stages) {
      validStageIds.add(st.id)
      if (st.dir) curriculumDirs.push(st.dir.replace(/\\/g, '/').replace(/\/$/, '') + '/')
      if (st.gateLink && !routeAliases.has(st.gateLink)) {
        errors.push(`Broken curriculum.json gateLink for stage ${st.id}: ${st.gateLink}`)
      }
      for (const lb of st.labs || []) {
        if (!routeAliases.has(lb.link)) {
          errors.push(`Broken curriculum.json lab link for stage ${st.id}: ${lb.link}`)
        }
      }
    }
  }
  for (const r of cur.roles || []) {
    if (r.start && !routeAliases.has(r.start)) {
      errors.push(`Broken curriculum.json role start link for ${r.id}: ${r.start}`)
    }
  }
}

// 2. Validate internal links, frontmatter, and KaTeX safety
const dynamicLinked = new Set()
let mountedCount = 0

for (const file of files) {
  const rel = path.relative(repoRoot, file).replace(/\\/g, '/')
  const docRel = path.relative(docsRoot, file).replace(/\\/g, '/')
  const raw = fs.readFileSync(file, 'utf-8')
  const body = stripCodeBlocks(raw)

  for (const m of body.matchAll(/!?\[[^\]]*\]\(([^)]+)\)/g)) {
    const rawHref = m[1].trim().split(/\s+/)[0]
    if (!rawHref || /^(https?:|mailto:|tel:|#|data:)/.test(rawHref)) continue
    const cleanPath = decodeURIComponent(rawHref.split('#')[0].split('?')[0])
    if (!cleanPath) continue

    if (cleanPath.startsWith('/')) {
      const normalized = cleanPath.replace(/\.md$/, '').replace(/\.html$/, '')
      const publicAsset = path.join(docsRoot, 'public', cleanPath.slice(1))
      const docsAsset = path.join(docsRoot, cleanPath.slice(1))
      if (!routeAliases.has(normalized) && !fs.existsSync(publicAsset) && !fs.existsSync(docsAsset)) {
        errors.push(`Dead internal link in ${rel}: (${rawHref})`)
      }
    } else {
      const resolved = path.resolve(path.dirname(file), cleanPath)
      const relToDocs = path.relative(docsRoot, resolved).replace(/\\/g, '/')
      if (relToDocs.startsWith('..')) {
        if (!fs.existsSync(resolved)) {
          errors.push(`Dead relative link in ${rel}: (${rawHref})`)
        }
        continue
      }
      const normRoute = ('/' + relToDocs).replace(/\.md$/, '').replace(/\.html$/, '')
      if (!routeAliases.has(normRoute) && !fs.existsSync(resolved)) {
        errors.push(`Dead relative link in ${rel}: (${rawHref})`)
      }
    }
  }

  const fm = parseFrontmatter(raw)
  const inLearnDir = curriculumDirs.some((d) => docRel.startsWith(d))
  if (inLearnDir) {
    dynamicLinked.add(toRoute(file))
  }

  if (fm?.stageId) {
    if (!validStageIds.has(fm.stageId)) {
      errors.push(`Unknown stageId "${fm.stageId}" in ${rel}`)
    } else {
      mountedCount += 1
      dynamicLinked.add(toRoute(file))
    }
  }

  // Strict checks for learn/ labs/ and any doc with frontmatter stageId
  const strictCheck =
    ((docRel.startsWith('learn/') || docRel.startsWith('labs/')) && !docRel.endsWith('index.md')) ||
    Boolean(fm?.stageId)

  if (strictCheck) {
    if (!fm) {
      errors.push(`Missing YAML frontmatter in ${rel}`)
    } else {
      if ((docRel.startsWith('learn/') || docRel.startsWith('labs/')) && !docRel.endsWith('index.md')) {
        for (const req of ['title', 'stage', 'difficulty', 'readingTime']) {
          if (!fm[req]) errors.push(`Missing frontmatter key "${req}" in ${rel}`)
        }
      }
      // Check unquoted ': ' inside title line
      const fmRaw = raw.match(/^---\r?\n([\s\S]*?)\r?\n---/)?.[1] || ''
      for (const ln of fmRaw.split(/\r?\n/)) {
        const tm = ln.match(/^title:\s+([^"'\n].*)$/)
        if (tm && tm[1].includes(': ')) {
          errors.push(`Unquoted ": " in YAML title in ${rel}: ${ln}`)
        }
      }
    }

    for (const m of body.matchAll(/\$\$[\s\S]*?\$\$|\$[^$\n]+\$/g)) {
      if (m[0].includes('%')) {
        errors.push(`Percent sign inside LaTeX math in ${rel}: ${m[0].slice(0, 60)}`)
      }
    }
    for (const line of body.split(/\r?\n/)) {
      if (/^#{1,6}\s+/.test(line) && line.includes('$')) {
        errors.push(`Inline math in Markdown heading in ${rel}: ${line.slice(0, 60)}`)
      }
    }
  }
}

// 3. Validate static links inside docs/.vitepress/config.mts
const cfg = fs.readFileSync(configPath, 'utf-8')
const navLinks = [...cfg.matchAll(/link:\s*'(\/[^']*)'/g)].map((m) => m[1])
const linkedSet = new Set(dynamicLinked)
for (const lnk of navLinks) {
  const norm = lnk.split('#')[0].replace(/\.html$/, '')
  linkedSet.add(norm)
  if (!routeAliases.has(norm)) {
    errors.push(`Broken config.mts link: '${lnk}'`)
  }
}

// 4. Orphan route detection
const orphans = []
for (const r of routes) {
  if (r === '/' || r === '/about') continue
  const trimmed = r.endsWith('/') && r.length > 1 ? r.slice(0, -1) : r
  if (!linkedSet.has(r) && !linkedSet.has(trimmed)) {
    orphans.push(r)
  }
}
if (orphans.length > 0) {
  warnings.push(`Unlinked routes not referenced in config.mts or curriculum (${orphans.length}): ${orphans.slice(0, 10).join(', ')}`)
}

// 5. URL Manifest check
const sortedRoutes = [...routes].sort()
if (updateManifest) {
  fs.writeFileSync(
    manifestPath,
    JSON.stringify({ count: sortedRoutes.length, routes: sortedRoutes }, null, 2) + '\n',
    'utf-8'
  )
  console.log(`Updated ${path.relative(repoRoot, manifestPath)} (${sortedRoutes.length} routes).`)
} else if (fs.existsSync(manifestPath)) {
  const prev = JSON.parse(fs.readFileSync(manifestPath, 'utf-8'))
  const removed = (prev.routes || []).filter((r) => !routes.has(r))
  if (removed.length > 0) {
    errors.push(
      `URL manifest regression: ${removed.length} previously published route(s) disappeared: ${removed.slice(0, 15).join(', ')}`
    )
  }
  const added = sortedRoutes.filter((r) => !(prev.routes || []).includes(r))
  if (added.length > 0) {
    warnings.push(`${added.length} new route(s) not yet recorded in url-manifest.json (run npm run manifest).`)
  }
}

if (!fs.existsSync(path.join(repoRoot, 'GLOSSARY.md'))) {
  errors.push('Missing root GLOSSARY.md')
}

console.log(
  `Checked ${files.length} markdown files, ${navLinks.length} static config links, ${dynamicLinked.size} curriculum routes (${mountedCount} mounted via stageId), ${sortedRoutes.length} total routes.`
)
if (warnings.length > 0) {
  console.log('\nWarnings:')
  for (const w of warnings) console.log(`  [WARN] ${w}`)
}
if (errors.length > 0) {
  console.error('\nErrors:')
  for (const e of errors) console.error(`  [ERR]  ${e}`)
  process.exit(1)
}
console.log('All documentation checks passed.')
