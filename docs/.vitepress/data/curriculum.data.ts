import { loadCurriculum, type CurriculumData } from './curriculum.shared'

declare const data: CurriculumData
export { data }

export default {
  watch: ['../../learn/curriculum.json', '../../**/*.md'],
  load(): CurriculumData {
    return loadCurriculum()
  }
}
