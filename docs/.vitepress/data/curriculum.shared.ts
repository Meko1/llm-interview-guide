import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export interface LabRef {
  text: string
  link: string
}

export interface CurriculumArticle {
  title: string
  shortTitle: string
  link: string
  relPath: string
  stageId: string
  trackRole: 'core' | 'deep-dive' | 'playbook' | 'reference'
  order: number
  difficulty?: string
  readingTime?: string
  section: string
}

export interface StageConfig {
  id: string
  code: string
  name: string
  title: string
  navBucket: string
  cycle: string
  accent: string
  accentSoft: string
  dir: string
  gateLink: string
  deliverable: string
  goal: string
  labs: LabRef[]
  keywords: string[]
}

export interface ResolvedStage extends StageConfig {
  coreChapters: CurriculumArticle[]
  deepDives: CurriculumArticle[]
  playbooks: CurriculumArticle[]
}

export interface RolePath {
  id: string
  label: string
  cycle: string
  start: string
  startText: string
  stageIds: string[]
  summary: string
  focus: string[]
}

export interface CurriculumData {
  version: number
  title: string
  subtitle: string
  stages: ResolvedStage[]
  roles: RolePath[]
  stageById: Record<string, { id: string; code: string; name: string; accent: string; accentSoft: string }>
}

const docsRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..')
const curriculumConfigPath = path.join(docsRoot, 'learn', 'curriculum.json')

function walkMarkdown(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (
      entry.name.startsWith('.') ||
      entry.name === 'superpowers' ||
      entry.name === 'node_modules' ||
      entry.name === 'public'
    ) {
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

function unquote(val: string): string {
  const s = val.trim()
  if ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'"))) {
    return s.slice(1, -1)
  }
  return s
}

function parseSimpleFrontmatter(raw: string): Record<string, string> {
  const m = raw.match(/^---\r?\n([\s\S]*?)\r?\n---/)
  if (!m) return {}
  const out: Record<string, string> = {}
  for (const line of m[1].split(/\r?\n/)) {
    const kv = line.match(/^([A-Za-z0-9_]+):\s*(.+)$/)
    if (kv) {
      out[kv[1]] = unquote(kv[2])
    }
  }
  return out
}

function extractH1(raw: string): string {
  const body = raw.replace(/^---\r?\n[\s\S]*?\r?\n---/, '')
  const m = body.match(/^#\s+(.+)$/m)
  return m ? m[1].trim() : ''
}

function filenameOrder(relPath: string): number {
  const base = path.basename(relPath, '.md')
  const m = base.match(/^(\d+)-/)
  return m ? parseInt(m[1], 10) : 500
}

function toRoute(relPath: string): string {
  if (relPath === 'index.md') return '/'
  if (relPath.endsWith('/index.md')) return '/' + relPath.slice(0, -'index.md'.length)
  return '/' + relPath.slice(0, -3)
}

function deriveShortTitle(title: string, relPath: string): string {
  const base = path.basename(relPath, '.md')
  const numMatch = base.match(/^(\d+)-/)
  const clean = title.replace(/^L\d-\d+\s*/, '').replace(/：.*$/, '').trim()
  if (numMatch) {
    const prefix = numMatch[1]
    if (clean.startsWith(prefix)) return clean
    return `${prefix} ${clean}`
  }
  return title
}

export function loadCurriculum(): CurriculumData {
  const rawCfg = JSON.parse(fs.readFileSync(curriculumConfigPath, 'utf-8')) as {
    version: number
    title: string
    subtitle: string
    stages: StageConfig[]
    roles: RolePath[]
  }

  const stageMap = new Map<string, ResolvedStage>()
  const dirToStage = new Map<string, string>()

  for (const st of rawCfg.stages) {
    stageMap.set(st.id, {
      ...st,
      coreChapters: [],
      deepDives: [],
      playbooks: []
    })
    if (st.dir) {
      dirToStage.set(st.dir.replace(/\\/g, '/').replace(/\/$/, '') + '/', st.id)
    }
  }

  const files = walkMarkdown(docsRoot)
  for (const full of files) {
    const rel = path.relative(docsRoot, full).replace(/\\/g, '/')
    if (rel === 'index.md' || rel === 'learn/index.md' || rel === 'labs/index.md') continue
    const raw = fs.readFileSync(full, 'utf-8')
    const fm = parseSimpleFrontmatter(raw)

    let stageId = fm.stageId || ''
    let defaultRole: CurriculumArticle['trackRole'] = 'deep-dive'

    if (!stageId) {
      for (const [prefix, id] of dirToStage.entries()) {
        if (rel.startsWith(prefix)) {
          stageId = id
          defaultRole = 'core'
          break
        }
      }
    } else {
      for (const [prefix, id] of dirToStage.entries()) {
        if (rel.startsWith(prefix) && id === stageId) {
          defaultRole = 'core'
          break
        }
      }
    }

    if (!stageId || !stageMap.has(stageId)) continue

    const section = rel.includes('/') ? rel.split('/')[0] : 'root'
    const rawRole = fm.trackRole
    const trackRole: CurriculumArticle['trackRole'] =
      rawRole === 'core' || rawRole === 'deep-dive' || rawRole === 'playbook' || rawRole === 'reference'
        ? rawRole
        : section === 'interview'
          ? 'playbook'
          : defaultRole

    const title = fm.title || extractH1(raw) || path.basename(rel, '.md')
    const order = fm.order ? Number(fm.order) : filenameOrder(rel)

    const article: CurriculumArticle = {
      title,
      shortTitle: fm.shortTitle || deriveShortTitle(title, rel),
      link: toRoute(rel),
      relPath: rel,
      stageId,
      trackRole,
      order: Number.isFinite(order) ? order : 500,
      difficulty: fm.difficulty,
      readingTime: fm.readingTime,
      section
    }

    const bucket = stageMap.get(stageId)!
    if (trackRole === 'core') {
      bucket.coreChapters.push(article)
    } else if (trackRole === 'playbook') {
      bucket.playbooks.push(article)
    } else {
      bucket.deepDives.push(article)
    }
  }

  const sorter = (a: CurriculumArticle, b: CurriculumArticle) =>
    a.order !== b.order ? a.order - b.order : a.relPath.localeCompare(b.relPath)

  const stages: ResolvedStage[] = []
  const stageById: CurriculumData['stageById'] = {}

  for (const st of rawCfg.stages) {
    const resolved = stageMap.get(st.id)!
    resolved.coreChapters.sort(sorter)
    resolved.deepDives.sort(sorter)
    resolved.playbooks.sort(sorter)
    stages.push(resolved)
    stageById[st.id] = {
      id: st.id,
      code: st.code,
      name: st.name,
      accent: st.accent,
      accentSoft: st.accentSoft
    }
  }

  return {
    version: rawCfg.version,
    title: rawCfg.title,
    subtitle: rawCfg.subtitle,
    stages,
    roles: rawCfg.roles,
    stageById
  }
}

export function buildLearnSidebarFromCurriculum() {
  const data = loadCurriculum()
  return [
    {
      text: '总览与动态路线',
      items: [{ text: '学习路径全景地图', link: '/learn/' }]
    },
    ...data.stages.map((st) => ({
      text: `${st.code}：${st.name}`,
      collapsed: false,
      items: st.coreChapters.map((ch) => ({
        text: ch.shortTitle,
        link: ch.link
      }))
    }))
  ]
}

export function buildLearnNavGroupsFromCurriculum() {
  const data = loadCurriculum()
  const buckets = new Map<string, ResolvedStage[]>()
  for (const st of data.stages) {
    const key = st.navBucket || '学习主线'
    if (!buckets.has(key)) buckets.set(key, [])
    buckets.get(key)!.push(st)
  }
  return [...buckets.entries()].map(([bucketTitle, stageList]) => {
    const dirs = stageList.map((s) => s.dir.replace(/^learn\//, '')).join('|')
    return {
      text: bucketTitle,
      activeMatch: `^/learn/(${dirs})/`,
      items: stageList.map((st) => ({
        text: `${st.code}（${st.name}）`,
        items: st.coreChapters.map((ch) => ({
          text: ch.shortTitle,
          link: ch.link
        }))
      }))
    }
  })
}
