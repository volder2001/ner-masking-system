export interface BBox {
  x: number
  y: number
  w: number
  h: number
}

export interface Entity {
  id: string
  page: number
  type: string
  text: string
  normal_form: string
  bbox: BBox
  is_masked: boolean
  manual?: boolean
}

export interface PairSide {
  ids: string[]
  type: string
  text: string
  normal_form: string
}

export interface SubjectMoneyPair {
  page: number
  subject: PairSide
  money: PairSide
  context?: string | null
}

export interface DocumentPage {
  page: number
  width: number
  height: number
  image_base64: string | null
  entities: Entity[]
  entities_count: number
  subject_money_pairs: SubjectMoneyPair[]
  text?: string
  error?: string
}

export interface DictionaryResponse {
  dictionary: Record<string, string[]>
  categories: string[]
  total: number
  updated_at: string | null
}

export interface AnalyzeResponse {
  document_id: string
  filename: string
  page_count: number
  total_page_count: number
  truncated: boolean
  pages: DocumentPage[]
  entities_count: number
  image_base64?: string | null
  entities?: Entity[]
  subject_money_pairs?: SubjectMoneyPair[]
}
