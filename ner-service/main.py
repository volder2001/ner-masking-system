"""
ner-service/main.py
FINAL PRODUCTION v29: Чистый Yargy morph_pipeline (без ручных костылей морфологии) + Гибридный алгоритм связывания
"""

from fastapi import FastAPI, HTTPException
from auth import install_auth
from pydantic import BaseModel
from typing import List, Dict, Optional, Set, Tuple
import copy
import json
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
import pymorphy3

from natasha import MorphVocab, MoneyExtractor, DatesExtractor, NamesExtractor
from yargy import Parser
from yargy.pipelines import morph_pipeline
from yargy.interpretation import fact

import io
import pytesseract
from pdf2image import convert_from_bytes, pdfinfo_from_bytes
from PIL import Image, ImageOps
from fastapi import UploadFile, File


from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import os


app = FastAPI(title="NER Service", version="1.0.0")
install_auth(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# 1. ИНИЦИАЛИЗАЦИЯ
# ==========================================
morph_vocab = MorphVocab()
money_extractor = MoneyExtractor(morph_vocab)
date_extractor = DatesExtractor(morph_vocab)
names_extractor = NamesExtractor(morph_vocab)
morph = pymorphy3.MorphAnalyzer()

ADDRESS_MARKERS: Set[str] = {
    'ул.', 'улица', 'пр.', 'проспект', 'д.', 'дом', 'кв.', 'квартира',
    'г.', 'город', 'пер.', 'переулок', 'бул.', 'бульвар', 'ш.', 'шоссе',
    'ул', 'пр', 'д', 'кв', 'г', 'пер', 'бул', 'ш',
    'обл.', 'область', 'р-н', 'район', 'с.', 'село', 'п.', 'поселок',
    'мкр.', 'микрорайон', 'наб.', 'набережная', 'туп.', 'тупик',
    'республика', 'республики', 'край', 'края', 'автономный округ'
}

# ==========================================
# 1.1. ВАЛИДАЦИЯ ФИО (защита от ложных NAME)
# ==========================================
NAME_INITIAL_RE = re.compile(r'^[А-ЯЁA-Z]\.(?:\s*[А-ЯЁA-Z]\.)?$')
NAME_GRAMMEMES: Set[str] = {'Name', 'Surn', 'Patr'}
NAME_STOPWORDS: Set[str] = {
    'договор', 'соглашение', 'акт', 'приказ', 'решение', 'определение',
    'постановление', 'суд', 'судья', 'истец', 'ответчик', 'должник',
    'взыскатель', 'банк', 'общество', 'организация', 'предприятие',
    'компания', 'фонд', 'лист', 'приложение', 'устав', 'капитал',
    'кредит', 'займ', 'заём', 'расписка', 'доверенность', 'заявление',
    'уведомление', 'требование', 'претензия', 'рид',
}

# Типичные русские фамильные окончания (с падежными формами)
SURNAME_SUFFIX_RE = re.compile(
    r'(?:'
    r'(?:ов|ев|ёв|ин|ын)(?:а|у|ым|ом|е|ой|ы|ых|ыми|ую|ою)?'
    r'|(?:ск|цк)(?:ий|ая|ого|ому|им|ом|ой|ие|их|ими|ую)'
    r'|(?:енко|ко|ук|юк|ич|ян|ан|дзе|швили|оглы|кызы)'
    r'|ой'
    r')$'
)

PERSON_MARKERS: Set[str] = {
    'гражданин', 'гражданка', 'граждане', 'должник', 'должница',
    'должники', 'истец', 'истица', 'ответчик', 'ответчица', 'взыскатель',
    'судья', 'представитель', 'заявитель', 'фио', 'ф.и.о', 'лицо',
    'физлицо', 'кредитор', 'заемщик', 'заёмщик', 'ип', 'подписал',
    'подписала', 'подписали', 'заключил', 'заключила', 'заключили',
    'обратился', 'обратилась', 'просит', 'указал', 'указала',
}

PERSON_MARKER_PHRASES: Tuple[str, ...] = (
    'физическое лицо', 'юридическое лицо', 'в лице', 'от имени',
    'в отношении', 'а также', 'именуемый в дальнейшем',
    'именуемая в дальнейшем',
)

PERSON_PREPOSITIONS: Set[str] = {
    'с', 'со', 'у', 'к', 'ко', 'от', 'до', 'для', 'про', 'о', 'об',
}

PERSON_VERBS: Set[str] = {
    'подписал', 'подписала', 'подписали', 'заключил', 'заключила',
    'заключили', 'обратился', 'обратилась', 'просит', 'указал',
    'указала', 'пояснил', 'пояснила', 'сообщил', 'сообщила',
    'представил', 'представила', 'явился', 'явилась', 'проживает',
    'зарегистрирован', 'зарегистрирована', 'неявился', 'неявилась',
}

ORG_MARKERS: Set[str] = {
    'ооо', 'оао', 'пао', 'ао', 'зао', 'банк', 'фонд', 'компания',
    'общество', 'организация', 'предприятие', 'учреждение',
}

NAME_WORD_RE = re.compile(r'[А-ЯЁа-яёA-Za-z][А-ЯЁа-яёA-Za-z\-]*')


def _token_name_kinds(token: str) -> Set[str]:
    kinds: Set[str] = set()
    for parse in morph.parse(token):
        kinds |= parse.tag.grammemes & NAME_GRAMMEMES
    return kinds


def _is_initial(token: str) -> bool:
    return bool(NAME_INITIAL_RE.fullmatch(token.strip()))


def extract_valid_person_name(text: str) -> Optional[Tuple[str, int, int]]:
    """
    Находит в найденном Natasha фрагменте непрерывный участок, который
    действительно похож на ФИО. Возвращает (текст, start, end) относительно text.
    Это позволяет отрезать лишние слова, которые OCR приклеил к имени
    (например, «Иван Иванович Паспорт» -> «Иван Иванович»).
    """
    tokens: List[Tuple[int, int, str]] = []
    for match in re.finditer(r'\S+', text):
        raw = match.group(0)
        cleaned = raw.strip(',;:«»"\'()')
        if not cleaned:
            continue
        start = match.start() + raw.find(cleaned)
        tokens.append((start, start + len(cleaned), cleaned))

    if not tokens:
        return None

    classified: List[Tuple[int, int, str, Optional[Set[str]]]] = []
    for start, end, token in tokens:
        if _is_initial(token):
            classified.append((start, end, 'initial', None))
            continue

        core = token.strip('.')
        if not core or not core[0].isupper():
            classified.append((start, end, 'other', None))
            continue

        parts = [part for part in re.split(r'[-–]', core) if part]
        kinds: Set[str] = set()
        is_name_token = bool(parts)
        for part in parts:
            if part.casefold() in NAME_STOPWORDS:
                is_name_token = False
                break
            part_kinds = _token_name_kinds(part)
            if not part_kinds:
                is_name_token = False
                break
            kinds |= part_kinds

        classified.append(
            (start, end, 'name' if is_name_token else 'other', kinds or None)
        )

    best: Optional[Tuple[str, int, int]] = None
    index = 0
    while index < len(classified):
        if classified[index][2] == 'other':
            index += 1
            continue

        run_end = index
        words: List[Set[str]] = []
        initials = 0
        while run_end < len(classified) and classified[run_end][2] != 'other':
            kind = classified[run_end][2]
            kinds = classified[run_end][3]
            if kind == 'initial':
                initials += 1
            elif kinds:
                words.append(kinds)
            run_end += 1

        valid = False
        if words and len(words) + initials >= 2:
            has_surn = any('Surn' in kinds for kinds in words)
            has_patr = any('Patr' in kinds for kinds in words)
            has_name = any('Name' in kinds for kinds in words)
            if len(words) >= 2:
                valid = has_surn or has_patr
            else:
                valid = has_surn or has_name
            valid = valid and (has_name or has_surn or has_patr)

        if valid:
            start = classified[index][0]
            end = classified[run_end - 1][1]
            if best is None or (end - start) > (best[2] - best[1]):
                best = (text[start:end], start, end)
        index = run_end

    return best


def _name_scores(token: str) -> Tuple[float, float, float]:
    """Возвращает (Name/Patr score, Surn score, Geox/Orgn score)."""
    name_score = 0.0
    surn_score = 0.0
    geo_score = 0.0
    for parse in morph.parse(token):
        grammemes = parse.tag.grammemes
        if 'Surn' in grammemes:
            surn_score = max(surn_score, parse.score)
        elif 'Name' in grammemes or 'Patr' in grammemes:
            name_score = max(name_score, parse.score)
        if 'Geox' in grammemes or 'Orgn' in grammemes:
            geo_score = max(geo_score, parse.score)
    return name_score, surn_score, geo_score


def _is_name_candidate_word(word: str) -> bool:
    if len(word) < 3 or not word[0].isupper():
        return False
    if word.lower() in NAME_STOPWORDS:
        return False

    name_score, surn_score, geo_score = _name_scores(word)
    if geo_score > 0 and geo_score >= max(name_score, surn_score):
        return False

    return name_score > 0 or surn_score > 0 or bool(SURNAME_SUFFIX_RE.search(word.lower()))


def extract_heuristic_surnames(text: str) -> List[Tuple[str, int, int]]:
    """
    Добирает одиночные фамилии, которые Natasha/pymorphy не знают
    (например, «Дядов»), если рядом есть явный контекст:
    «и»/запятая + вторая фамилия, «гражданин/должник/судья/ИП», предлог,
    глагол подписи или фамилия уверенно распознаётся pymorphy.
    """
    words = [(match.start(), match.end(), match.group(0)) for match in NAME_WORD_RE.finditer(text)]
    results: List[Tuple[str, int, int]] = []

    for index, (start, end, word) in enumerate(words):
        if not _is_name_candidate_word(word):
            continue
        if is_address_context(text, start):
            continue

        prev_word = words[index - 1][2].lower() if index > 0 else ''
        next_word = words[index + 1][2].lower() if index + 1 < len(words) else ''

        if prev_word in ORG_MARKERS:
            continue

        name_score, surn_score, geo_score = _name_scores(word)

        # Уверенная фамилия по pymorphy — можно и без контекста
        context = surn_score >= 0.5

        if not context and prev_word in PERSON_MARKERS:
            context = True

        if not context:
            prefix = text[max(0, start - 40):start].lower()
            if any(phrase in prefix for phrase in PERSON_MARKER_PHRASES):
                context = True

        if not context and next_word in PERSON_VERBS:
            context = True

        if not context and prev_word in PERSON_PREPOSITIONS and surn_score > 0:
            context = True

        # «Дядов и Волков», «Дявдов или Петров»
        if not context and index > 1 and prev_word in {'и', 'или'}:
            if _is_name_candidate_word(words[index - 2][2]):
                context = True
        if not context and index + 2 < len(words) and next_word in {'и', 'или'}:
            if _is_name_candidate_word(words[index + 2][2]):
                context = True

        # «Дядов, Волков»
        if not context and index > 0:
            gap = text[words[index - 1][1]:start]
            if (',' in gap or ';' in gap) and _is_name_candidate_word(words[index - 1][2]):
                context = True
        if not context and index + 1 < len(words):
            gap = text[end:words[index + 1][0]]
            if (',' in gap or ';' in gap) and _is_name_candidate_word(words[index + 1][2]):
                context = True

        if context:
            results.append((word, start, end))

    return results


DICT_PATH = Path(os.getenv("DICTIONARY_PATH", "/app/data/dictionary.json"))
DEFAULT_DICTIONARY = {"SUBJECT": ["квартира"], "NOT_SUBJECT": ["отсутствует акт"]}
DICTIONARY_LOCK = threading.RLock()


def load_dictionary() -> Dict[str, List[str]]:
    if DICT_PATH.exists():
        try:
            with open(DICT_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                result: Dict[str, List[str]] = {}
                for category, phrases in data.items():
                    if isinstance(phrases, list):
                        result[str(category)] = [
                            str(phrase) for phrase in phrases if str(phrase).strip()
                        ]
                if result:
                    return result
        except (json.JSONDecodeError, OSError):
            pass
    return copy.deepcopy(DEFAULT_DICTIONARY)


# ==========================================
# 2. ЧИСТЫЙ YARGY ДЛЯ СЛОВАРЯ (БЕЗ КОСТЫЛЕЙ)
# ==========================================
def normalize_phrase(phrase: str) -> str:
    return " ".join(str(phrase or "").split()).strip()


def clean_phrase_for_parser(phrase: str) -> str:
    return " ".join(word.strip(".,;:-") for word in normalize_phrase(phrase).split())


def build_dictionary_parser(dictionary_data: Dict[str, List[str]]):
    """morph_pipeline сам знает все формы слов: госпошлина -> госпошлину и т.д."""
    all_phrases: List[str] = []
    for phrases in dictionary_data.values():
        for phrase in phrases:
            clean_phrase = clean_phrase_for_parser(phrase)
            if clean_phrase:
                all_phrases.append(clean_phrase)

    if not all_phrases:
        return None
    return Parser(morph_pipeline(all_phrases))


def save_dictionary(dictionary_data: Dict[str, List[str]]) -> None:
    DICT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = DICT_PATH.with_name(f"{DICT_PATH.name}.tmp")
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(dictionary_data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp_path, DICT_PATH)


def update_dictionary(mutator, persist: bool = True) -> Dict[str, List[str]]:
    """Атомарно применяет изменение к копии словаря и пересобирает парсер."""
    global dictionary, DICT_PARSER

    with DICTIONARY_LOCK:
        data = copy.deepcopy(dictionary) if persist else load_dictionary()
        mutator(data)
        parser = build_dictionary_parser(data)

        if persist:
            save_dictionary(data)

        dictionary = data
        DICT_PARSER = parser
        return data


def dictionary_updated_at() -> Optional[str]:
    if not DICT_PATH.exists():
        return None
    try:
        return datetime.fromtimestamp(
            DICT_PATH.stat().st_mtime, tz=timezone.utc
        ).isoformat()
    except OSError:
        return None


def dictionary_payload(dictionary_data: Dict[str, List[str]]) -> Dict:
    return {
        "dictionary": dictionary_data,
        "categories": list(dictionary_data.keys()),
        "total": sum(len(phrases) for phrases in dictionary_data.values()),
        "updated_at": dictionary_updated_at(),
    }


def find_phrase_index(phrases: List[str], phrase: str) -> Optional[int]:
    target = normalize_phrase(phrase).casefold()
    for index, existing in enumerate(phrases):
        if normalize_phrase(existing).casefold() == target:
            return index
    return None


def validate_category(category: str) -> str:
    value = normalize_phrase(category)
    if not value:
        raise HTTPException(status_code=400, detail="Категория не может быть пустой")
    if len(value) > 64:
        raise HTTPException(status_code=400, detail="Слишком длинное название категории")
    return value


def validate_phrase(phrase: str) -> str:
    value = normalize_phrase(phrase)
    if not value:
        raise HTTPException(status_code=400, detail="Фраза не может быть пустой")
    if len(value) > 300:
        raise HTTPException(
            status_code=400, detail="Фраза слишком длинная (максимум 300 символов)"
        )
    return value


def get_category_for_matched_text(
    matched_text: str,
    dictionary_data: Optional[Dict[str, List[str]]] = None,
) -> Optional[str]:
    """
    Определяет категорию (SUBJECT/NOT_SUBJECT) для найденного текста.
    Поскольку yargy нашел фразу в любой форме, мы лемматизируем найденный текст
    и сравниваем с лемматизированными фразами из словаря для точного определения категории.
    """
    data = dictionary_data if dictionary_data is not None else dictionary

    # Лемматизируем найденный текст
    matched_lemmas = set()
    for w in re.findall(r'\w+', matched_text.lower()):
        p = morph.parse(w)[0]
        if 'PREP' not in p.tag.grammemes and 'CONJ' not in p.tag.grammemes:
            matched_lemmas.add(p.normal_form)

    if not matched_lemmas:
        return None

    # Ищем совпадение в словаре
    for category, phrases in data.items():
        for phrase in phrases:
            clean_phrase = clean_phrase_for_parser(phrase)
            phrase_lemmas = set()
            for w in re.findall(r'\w+', clean_phrase.lower()):
                p = morph.parse(w)[0]
                if 'PREP' not in p.tag.grammemes and 'CONJ' not in p.tag.grammemes:
                    phrase_lemmas.add(p.normal_form)

            # Если леммы совпадают (или одна содержит другую), это наша категория
            if matched_lemmas & phrase_lemmas:
                return category

    return None


dictionary = load_dictionary()
DICT_PARSER = build_dictionary_parser(dictionary)

# ==========================================
# 3. ОСТАЛЬНЫЕ ПАТТЕРНЫ
# ==========================================
CUSTOM_PATTERNS = {
    'INN': re.compile(r'\bИНН\b\s*[:№]?\s*(\d{10}|\d{12})\b', re.IGNORECASE),
    'KPP': re.compile(r'\b(?:КПП|КИП)\b\s*[:№]?\s*(\d{9})\b', re.IGNORECASE),
    'OGRN': re.compile(r'\bОГРН(?:ИП)?\b\s*[:№]?\s*(\d{13}|\d{15})\b', re.IGNORECASE),
    'BIK': re.compile(r'\bБИК\b\s*[:№]?\s*(04\d{7})\b', re.IGNORECASE),
    'BANK_ACCOUNT': re.compile(r'(?:р/с|расч[её]т\.?|корр\.?\s*сч[её]т\.?)\s*[:№]?\s*(\d{20})\b', re.IGNORECASE),
    'PASSPORT': re.compile(r'паспорт.*?(?:серии?\s+)?(\d{2}\s?\d{2}|\d{4}).*?(?:номер\s+)?(\d{6})\b', re.IGNORECASE | re.DOTALL),
    'CONTRACT_NUMBER': re.compile(r'(?:договор|соглашение)\s*(?:№|N|номер)?\s*([A-Za-zА-Яа-я0-9\-/\.]*\d[A-Za-zА-Яа-я0-9\-/\.]*)', re.IGNORECASE),
}

MONEY_FALLBACKS = [
    re.compile(r'(\d{1,3}(?:\s?\d{3})*(?:[.,]\d{2})?)\s+(?:руб\.?|рублей|коп\.?|копеек|py6\.?|kon\.?)', re.IGNORECASE),
]

WORD_TOKEN_RE = re.compile(r'[А-Яа-яЁё]+(?:-[А-Яа-яЁё]+)*')
NUMBER_WORD_NORMS = {
    'ноль', 'нуль', 'один', 'два', 'три', 'четыре', 'пять', 'шесть',
    'семь', 'восемь', 'девять', 'десять', 'одиннадцать', 'двенадцать',
    'тринадцать', 'четырнадцать', 'пятнадцать', 'шестнадцать',
    'семнадцать', 'восемнадцать', 'девятнадцать', 'двадцать',
    'тридцать', 'сорок', 'пятьдесят', 'шестьдесят', 'семьдесят',
    'восемьдесят', 'девяносто', 'сто', 'двести', 'триста',
    'четыреста', 'пятьсот', 'шестьсот', 'семьсот', 'восемьсот',
    'девятьсот', 'тысяча', 'миллион', 'миллиард', 'триллион',
    'полтора', 'полтораста',
}
CURRENCY_WORD_NORMS = {
    'рубль': 'RUB',
    'руб': 'RUB',
    'копейка': 'RUB',
    'коп': 'RUB',
    'доллар': 'USD',
    'евро': 'EUR',
    'гривна': 'UAH',
    'тенге': 'KZT',
    'юань': 'CNY',
    'фунт': 'GBP',
}
_WORD_PARSE_CACHE: Dict[str, tuple[Optional[str], Optional[str]]] = {}


def _word_info(token: str) -> tuple[Optional[str], Optional[str]]:
    key = token.lower()
    cached = _WORD_PARSE_CACHE.get(key)
    if cached is not None:
        return cached
    parsed = morph.parse(key)[0]
    info = (parsed.normal_form, parsed.tag.POS)
    _WORD_PARSE_CACHE[key] = info
    return info


def iter_money_words(text: str):
    """Ищет суммы, записанные только словами: «сто тысяч рублей»."""
    tokens = list(WORD_TOKEN_RE.finditer(text))
    index = 0
    while index < len(tokens):
        normal, _ = _word_info(tokens[index].group(0))
        if normal not in NUMBER_WORD_NORMS:
            index += 1
            continue

        end_index = index + 1
        while end_index < len(tokens):
            next_normal, _ = _word_info(tokens[end_index].group(0))
            if next_normal in NUMBER_WORD_NORMS:
                end_index += 1
                continue
            break

        if end_index < len(tokens):
            next_normal, _ = _word_info(tokens[end_index].group(0))
            currency = CURRENCY_WORD_NORMS.get(next_normal or '')
            if currency:
                start = tokens[index].start()
                end = tokens[end_index].end()
                phrase = re.sub(r'\s+', ' ', text[start:end]).strip()
                yield start, end, currency, phrase
                index = end_index + 1
                continue
        index += 1

# ==========================================
# 4. МОДЕЛИ ДАННЫХ
# ==========================================
class Entity(BaseModel):
    text: str
    normal_form: str
    type: str
    currency: Optional[str] = None
    start_pos: int
    end_pos: int
    confidence: float = 1.0

class SubjectMoneyPair(BaseModel):
    subject: Entity
    money: Optional[Entity] = None
    distance: Optional[int] = None
    context: Optional[str] = None

class NERRequest(BaseModel):
    text: str

class NERResponse(BaseModel):
    entities: List[Entity]
    subject_money_pairs: List[SubjectMoneyPair]
    case_info: Optional[Dict] = None

# ==========================================
# 5. ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ
# ==========================================
def extract_case_info(text: str) -> Dict:
    header_match = re.search(r'^(.*?)(?:РЕШИЛ:|ПОСТАНОВИЛ:|ОПРЕДЕЛИЛ:|ПРИКАЗЫВАЮ:)', text, re.IGNORECASE | re.DOTALL)
    header = header_match.group(1) if header_match else ""

    case_info = {'case_number': None, 'case_date': None, 'court_name': None, 'court_address': None, 'judge_name': None}
    if not header.strip():
        return case_info

    # 1. Номер дела: добавили "СУДЕБНЫЙ ПРИКАЗ" как триггер
    cn_match = re.search(
        r'(?:Дело|производство|дело|производство|СУДЕБНЫЙ ПРИКАЗ)\s*№?\s*([A-Za-zА-Яа-я0-9\-/\.]+?)(?=\n|$)', header,
        re.IGNORECASE)
    if cn_match:
        case_info['case_number'] = cn_match.group(1).strip()
    else:
        cn_match2 = re.search(
            r'\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+\d{4}\s+([0-9\-/\s]+?)(?=\n|$)',
            header, re.IGNORECASE)
        if cn_match2:
            case_info['case_number'] = cn_match2.group(1).strip()
        else:
            cn_match3 = re.search(r'№\s*(\d+[-/\s\d]+)', header)
            if cn_match3:
                case_info['case_number'] = cn_match3.group(1).strip()

    # 2. Дата дела
    date_match = re.search(
        r'(\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+\d{4})',
        header, re.IGNORECASE)
    if date_match:
        case_info['case_date'] = date_match.group(1)
    else:
        date_match2 = re.search(r'(\d{1,2}[.\-]\d{1,2}[.\-]\d{2,4})', header)
        if date_match2:
            case_info['case_date'] = date_match2.group(1)

    # 3. Наименование суда
    lines = header.strip().split('\n')
    court_lines = [line.strip() for line in lines[:5] if
                   line.strip() and len(line.strip()) > 10 and not re.search(r'\d{6}', line)]
    if court_lines:
        case_info['court_name'] = ' '.join(court_lines).strip()

    # 4. Адрес суда: сделали индекс опциональным, так как OCR часто его теряет или ставит в другом месте
    addr_match = re.search(
        r'((?:ул\.|улица|г\.|гор\.|город|пр\.|проспект|д\.|дом|обл\.|область).*?)(?=\n\n|ИНН|ОГРН|дата государственной регистрации|РЕШИЛ:|ПРИКАЗЫВАЮ:|$)',
        header, re.IGNORECASE | re.DOTALL)
    if addr_match:
        # Очищаем адрес от лишних переносов строк и мусора
        clean_addr = re.sub(r'\s+', ' ', addr_match.group(1)).strip()
        # Убираем хвосты, если там затесался ИНН или дата
        clean_addr = re.split(r'(?:ИНН|ОГРН|дата)', clean_addr, flags=re.IGNORECASE)[0].strip()
        case_info['court_address'] = clean_addr

    # 5. ФИО судьи
    judge_patterns = [
        r'([А-Я]\.\s*[А-Я]\.\s*[А-Я][а-я]+)',
        r'Мировой\s+судья.*?([А-Я][а-я]{2,})\s+(?:рассмотрев|подписал|вынес)',
        r'судья\s+([А-Я][а-я]+\s+[А-Я]\.\s*[А-Я]\.)',
    ]
    for pattern in judge_patterns:
        judge_match = re.search(pattern, header)
        if judge_match:
            case_info['judge_name'] = re.sub(r'\s+', ' ', judge_match.group(1)).strip()
            break

    if not case_info['judge_name']:
        footer_match = re.search(r'([А-Я]\.\s*[А-Я]\.\s*[А-Я][а-я]+)', text)
        if footer_match:
            case_info['judge_name'] = re.sub(r'\s+', ' ', footer_match.group(1)).strip()

    return case_info

def is_address_context(text: str, start_pos: int) -> bool:
    context_start = max(0, start_pos - 15)
    context = text[context_start:start_pos].lower().strip()
    for marker in ADDRESS_MARKERS:
        if context.endswith(marker) or context.endswith(marker + '. ') or context.endswith(marker + ' '):
            return True
    return False

# ==========================================
# 6. ЛОГИКА ИЗВЛЕЧЕНИЯ
# ==========================================
def extract_entities(text: str) -> Tuple[List[Entity], Dict]:
    entities = []
    case_info = extract_case_info(text)

    resolution_match = re.search(r'(?:РЕШИЛ:|ПОСТАНОВИЛ:|ОПРЕДЕЛИЛ:|ПРИКАЗЫВАЮ:)', text, re.IGNORECASE)
    resolution_start = resolution_match.end() if resolution_match else 0
    resolution_text = text[resolution_start:]

    def add_entity(word: str, entity_type: str, start: int, end: int, conf: float, currency: str = None, normal_form: str = None):
        if normal_form is None:
            normal_form = word if entity_type.startswith('MONEY') or entity_type == 'DATE' else morph.parse(word)[0].normal_form
        entities.append(Entity(
            text=word, normal_form=normal_form, type=entity_type,
            currency=currency, start_pos=start, end_pos=end, confidence=conf
        ))

    # А. ГЛОБАЛЬНЫЙ ПОИСК
    for match in names_extractor(text):
        word = text[match.start:match.stop]
        if len(word.split()) >= 2:
            if not is_address_context(text, match.start):
                if not any(char.isascii() and char.isalpha() for char in word):
                    candidate = extract_valid_person_name(word)
                    if candidate:
                        name_text, rel_start, rel_end = candidate
                        add_entity(
                            name_text,
                            'NAME',
                            match.start + rel_start,
                            match.start + rel_end,
                            0.95,
                        )

    for name_text, name_start, name_end in extract_heuristic_surnames(text):
        add_entity(name_text, 'NAME', name_start, name_end, 0.9, normal_form=name_text)

    for match in date_extractor(text):
        add_entity(text[match.start:match.stop], 'DATE', match.start, match.stop, 0.95)
    for pattern in [re.compile(r'\b\d{1,2}[.\-]\d{1,2}[.\-]\d{2,4}\b'), re.compile(r'["\']?\d{1,2}["\']?\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+\d{2,4}\s*г\.?', re.IGNORECASE)]:
        for match in pattern.finditer(text):
            add_entity(match.group(0), 'DATE', match.start(), match.end(), 0.95)

    for entity_type, pattern in CUSTOM_PATTERNS.items():
        for match in pattern.finditer(text):
            if entity_type == 'PASSPORT':
                series = match.group(1).replace(' ', '').replace('-', '')
                number = match.group(2)
                add_entity(f"{series} {number}", 'PASSPORT', match.start(), match.end(), 0.95, normal_form=f"{series} {number}")
            elif entity_type == 'BANK_ACCOUNT':
                add_entity(match.group(1), entity_type, match.start(), match.end(), 0.95, normal_form=match.group(1))
            else:
                add_entity(match.group(1), entity_type, match.start(), match.end(), 0.95, normal_form=match.group(1))

    # Б. ЛОКАЛЬНЫЙ ПОИСК (РЕЗОЛЮЦИЯ)
    for match in money_extractor(resolution_text):
        if hasattr(match.fact, 'currency') and match.fact.currency:
            add_entity(resolution_text[match.start:match.stop], f"MONEY_{match.fact.currency}",
                       match.start + resolution_start, match.stop + resolution_start, 0.95, currency=match.fact.currency)

    for start, end, currency, phrase in iter_money_words(resolution_text):
        add_entity(
            phrase,
            f"MONEY_{currency}",
            start + resolution_start,
            end + resolution_start,
            0.88,
            currency=currency,
            normal_form=phrase,
        )

    for pattern in MONEY_FALLBACKS:
        for match in pattern.finditer(resolution_text):
            text_match = match.group(0)
            start, end = match.start(), match.end()

            text_match = re.sub(r'\s+', ' ', text_match).strip()
            real_start = start + resolution_start
            real_end = end + resolution_start

            overlap = any(e.start_pos <= real_start < e.end_pos for e in entities if e.type.startswith('MONEY'))
            if not overlap:
                add_entity(text_match, 'MONEY_RUB', real_start, real_end, 0.90, currency='RUB', normal_form=text_match)

    # 1. SUBJECT / NOT_SUBJECT через ЧИСТЫЙ YARGY
    with DICTIONARY_LOCK:
        dict_parser = DICT_PARSER
        dictionary_snapshot = dictionary

    if dict_parser is not None:
        for match in dict_parser.findall(resolution_text):
            matched_text = resolution_text[match.span.start:match.span.stop]

            # Определяем категорию через лемматизацию (это надежно и использует силу yargy для поиска)
            category = get_category_for_matched_text(matched_text, dictionary_snapshot)

            if category:
                # Нормализуем найденный текст для normal_form
                norm_words = []
                for w in matched_text.split():
                    clean_w = re.sub(r'[^\w]', '', w)
                    if clean_w:
                        p = morph.parse(clean_w)[0]
                        if 'PREP' not in p.tag.grammemes and 'CONJ' not in p.tag.grammemes:
                            norm_words.append(p.normal_form)
                normal_form = " ".join(norm_words) if norm_words else matched_text

                add_entity(matched_text, category, match.span.start + resolution_start, match.span.stop + resolution_start, 0.9, normal_form=normal_form)

    # Б.2. ОТСЕКАЕМ ЛОЖНЫЕ ДЕНЬГИ (ОГРН/ИНН/КПП/БИК/счета/паспорт и т.п.)
    identifier_types = {'INN', 'KPP', 'OGRN', 'BIK', 'BANK_ACCOUNT'}
    identifier_spans = [
        (e.start_pos, e.end_pos) for e in entities if e.type in identifier_types
    ]

    def overlaps_identifier(entity: Entity) -> bool:
        for start, end in identifier_spans:
            if entity.start_pos < end and start < entity.end_pos:
                return True
        return False

    def looks_like_identifier_number(entity: Entity) -> bool:
        digits = re.sub(r'\D', '', entity.text)
        has_currency = bool(
            re.search(r'(?i)(руб|коп|₽|\$|€|\bpy6\b|\bkon\b|доллар|евро|\busd\b|\beur\b)', entity.text)
        )
        return len(digits) >= 10 and not has_currency

    entities = [
        e for e in entities
        if not (
            e.type.startswith('MONEY')
            and (overlaps_identifier(e) or looks_like_identifier_number(e))
        )
    ]

    # В. ДЕДУПЛИКАЦИЯ
    unique_entities = []
    sorted_entities = sorted(entities, key=lambda x: (x.start_pos, -(x.end_pos - x.start_pos)))
    for e in sorted_entities:
        overlapping = None
        for existing in unique_entities:
            if (existing.start_pos <= e.start_pos < existing.end_pos) or (existing.start_pos < e.end_pos <= existing.end_pos):
                overlapping = existing
                break
        # Числовая и словесная запись одной суммы могут пересекаться:
        # «125 000 (сто двадцать пять тысяч) рублей». Оставляем обе.
        money_pair = (
            overlapping is not None
            and e.type.startswith('MONEY')
            and overlapping.type.startswith('MONEY')
            and (e.start_pos, e.end_pos) != (overlapping.start_pos, overlapping.end_pos)
        )
        if overlapping is None or money_pair:
            unique_entities.append(e)

    return unique_entities, case_info


DATE_CORE_RE = re.compile(r'\d{1,2}[.\-/\s]\d{1,2}[.\-/\s]\d{2,4}')
MONTH_NAMES = {
    'января', 'февраля', 'марта', 'апреля', 'мая', 'июня', 'июля',
    'августа', 'сентября', 'октября', 'ноября', 'декабря',
    'январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль',
    'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь',
}


def _digit_pattern(value: str) -> str:
    digits = value.lstrip('0') or '0'
    return f'0?{digits}'


def _year_pattern(value: str) -> str:
    if len(value) == 4:
        return re.escape(value)
    return rf'(?:19|20)?{re.escape(value)}'


def _date_search_pattern(entity: Entity) -> Optional[re.Pattern]:
    """Строгий шаблон конкретной даты (без общего fallback по словам)."""
    text = entity.text.strip().lower()
    numeric = re.search(r'(\d{1,2})\D{1,3}(\d{1,2})\D{1,3}(\d{2,4})', text)
    if numeric:
        day, month, year = numeric.groups()
        return re.compile(
            rf'(?<!\d){_digit_pattern(day)}\D{{0,3}}{_digit_pattern(month)}'
            rf'\D{{0,3}}{_year_pattern(year)}(?!\d)'
        )

    named = re.search(r'(\d{1,2})\s+([А-Яа-яЁё]+)\s+(\d{2,4})', text)
    if named and named.group(2) in MONTH_NAMES:
        day, month, year = named.groups()
        return re.compile(
            rf'(?<!\d){_digit_pattern(day)}\s+{re.escape(month)}'
            rf'\s+{_year_pattern(year)}(?!\d)'
        )

    return None


def _entity_search_text(entity: Entity) -> str:
    """Текст для поиска в OCR: для дат — без «г.», для денег — только число."""
    text = entity.text.strip().lower().replace('\n', ' ').replace('\r', '')
    if entity.type == 'DATE':
        numeric = DATE_CORE_RE.search(text)
        if numeric:
            return re.sub(r'\s+', ' ', numeric.group(0)).strip()
        text = re.sub(r'\bг\.?\s*$', '', text).strip()
        text = re.sub(r'\bгода\s*$', '', text).strip()
    elif entity.type == 'MONEY_RUB':
        numbers = re.findall(r'\d{1,3}(?:\s?\d{3})*(?:[.,]\d{1,2})?', text)
        if numbers:
            return numbers[0]
    return text


def _fallback_bbox(entity: Entity, ocr_blocks: list) -> Optional[dict]:
    """
    Аккуратный fallback, если точное вхождение не найдено из-за OCR:
    требует покрытия минимум 60% значимых слов и не уходит далеко по строкам.
    Возвращает один объединённый bbox, а не по одному на каждый блок.
    """
    if entity.type == 'MONEY_RUB':
        return None

    target_text = _entity_search_text(entity)
    target_words = {w for w in re.findall(r'\w+', target_text) if len(w) >= 2}
    if not target_words:
        return None

    best_score = 0.0
    best_bbox = None

    for i, block in enumerate(ocr_blocks):
        block_words = set(re.findall(r'\w+', block['text'].lower()))
        found = block_words & target_words
        if not found:
            continue

        covered = [block]
        union_words = set(found)
        bottom = block['y'] + block['h']

        for nxt in ocr_blocks[i + 1:i + 6]:
            nxt_words = set(re.findall(r'\w+', nxt['text'].lower()))
            overlap = nxt_words & target_words
            if not overlap:
                break
            if nxt['y'] > bottom + 2 * max(b['h'] for b in covered):
                break
            covered.append(nxt)
            union_words |= overlap
            bottom = max(bottom, nxt['y'] + nxt['h'])
            if len(union_words) / len(target_words) >= 0.75:
                break

        score = len(union_words) / len(target_words)
        if score >= 0.6 and score > best_score:
            best_score = score
            min_x = min(b['x'] for b in covered)
            min_y = min(b['y'] for b in covered)
            max_x = max(b['x'] + b['w'] for b in covered)
            max_y = max(b['y'] + b['h'] for b in covered)
            best_bbox = {
                'x': min_x,
                'y': min_y,
                'w': max_x - min_x,
                'h': max_y - min_y,
            }

    return best_bbox


def match_ner_to_ocr(ner_entities: list, ocr_blocks: list, full_text: str) -> list:
    """
    Улучшенное сопоставление NER-сущностей с OCR-координатами.
    Находит ВСЕ вхождения каждой сущности и объединяет bbox.
    """
    # Важно: сохраняем reading order Tesseract, не сортируем по (y,x),
    # иначе в таблицах колонки перемешиваются и фразы/даты не находятся.
    text_with_positions = []
    for idx, block in enumerate(ocr_blocks):
        text = block['text']
        for ch in text:
            text_with_positions.append((ch.lower(), idx))
        text_with_positions.append((' ', idx))

    full_text_lower = ''.join([t[0] for t in text_with_positions])

    matched_entities = []
    used_positions = set()

    for entity in ner_entities:
        target_text = entity.text.strip().lower().replace('\n', ' ').replace('\r', '')
        target_norm = entity.normal_form.lower()
        search_text = _entity_search_text(entity)

        # Ищем все вхождения. Для дат — по строгому шаблону даты,
        # для имён/фраз — по границам слов.
        found_ranges = []
        date_pattern = _date_search_pattern(entity) if entity.type == 'DATE' else None

        if date_pattern is not None:
            for found in date_pattern.finditer(full_text_lower):
                found_ranges.append((found.start(), found.end()))
        elif len(search_text) >= 3:
            if entity.type == 'MONEY_RUB':
                start = 0
                while True:
                    pos = full_text_lower.find(search_text, start)
                    if pos == -1:
                        break
                    found_ranges.append((pos, pos + len(search_text)))
                    start = pos + 1
            else:
                word_boundary = r'[0-9A-Za-zА-Яа-яЁё]'
                pattern = re.compile(
                    rf'(?<!{word_boundary}){re.escape(search_text)}(?!{word_boundary})'
                )
                for found in pattern.finditer(full_text_lower):
                    found_ranges.append((found.start(), found.end()))

        # Для дат fallback запрещён: лучше пропустить, чем дать чужой bbox.
        if not found_ranges:
            if entity.type == 'DATE':
                continue
            bbox = _fallback_bbox(entity, ocr_blocks)
            if bbox:
                dedup_key = f"{target_norm}_fallback_{bbox['x']}_{bbox['y']}"
                if dedup_key not in used_positions:
                    used_positions.add(dedup_key)
                    matched_entities.append({
                        "id": str(uuid.uuid4()),
                        "type": entity.type,
                        "text": entity.text,
                        "normal_form": entity.normal_form,
                        "bbox": bbox,
                        "is_masked": True,
                    })
            continue

        # Обрабатываем все найденные вхождения
        for pos_start, pos_end in found_ranges:
            covered_blocks = []
            for i in range(pos_start, min(pos_end, len(text_with_positions))):
                block_idx = text_with_positions[i][1]
                if block_idx not in covered_blocks:
                    covered_blocks.append(block_idx)

            if covered_blocks:
                min_x = min(ocr_blocks[i]['x'] for i in covered_blocks)
                min_y = min(ocr_blocks[i]['y'] for i in covered_blocks)
                max_x = max(ocr_blocks[i]['x'] + ocr_blocks[i]['w'] for i in covered_blocks)
                max_y = max(ocr_blocks[i]['y'] + ocr_blocks[i]['h'] for i in covered_blocks)

                dedup_key = f"{target_norm}_{pos_start}"
                if dedup_key not in used_positions:
                    used_positions.add(dedup_key)
                    matched_entities.append({
                        "id": str(uuid.uuid4()),
                        "type": entity.type,
                        "text": entity.text,
                        "normal_form": entity.normal_form,
                        "bbox": {
                            "x": min_x,
                            "y": min_y,
                            "w": max_x - min_x,
                            "h": max_y - min_y
                        },
                        "is_masked": True
                    })

    return matched_entities

def _bbox_iou(a: dict, b: dict) -> float:
    ax2, ay2 = a['x'] + a['w'], a['y'] + a['h']
    bx2, by2 = b['x'] + b['w'], b['y'] + b['h']
    ix = max(0, min(ax2, bx2) - max(a['x'], b['x']))
    iy = max(0, min(ay2, by2) - max(a['y'], b['y']))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    union = a['w'] * a['h'] + b['w'] * b['h'] - inter
    return inter / union if union > 0 else 0.0


def _box_contained(inner: dict, outer: dict, tolerance: int = 2) -> bool:
    return (
        inner['x'] >= outer['x'] - tolerance
        and inner['y'] >= outer['y'] - tolerance
        and inner['x'] + inner['w'] <= outer['x'] + outer['w'] + tolerance
        and inner['y'] + inner['h'] <= outer['y'] + outer['h'] + tolerance
    )


def _boxes_on_same_line(a: dict, b: dict, max_gap: Optional[int] = None) -> bool:
    ay2, by2 = a['y'] + a['h'], b['y'] + b['h']
    overlap_y = min(ay2, by2) - max(a['y'], b['y'])
    if overlap_y <= 0:
        return False
    if overlap_y < 0.5 * max(1, min(a['h'], b['h'])):
        return False
    gap = max(0, max(a['x'], b['x']) - min(a['x'] + a['w'], b['x'] + b['w']))
    threshold = max_gap if max_gap is not None else max(3 * max(a['h'], b['h']), 120)
    return gap <= threshold


def _merge_boxes(a: dict, b: dict) -> dict:
    x1, y1 = min(a['x'], b['x']), min(a['y'], b['y'])
    x2 = max(a['x'] + a['w'], b['x'] + b['w'])
    y2 = max(a['y'] + a['h'], b['y'] + b['h'])
    return {'x': x1, 'y': y1, 'w': x2 - x1, 'h': y2 - y1}


def deduplicate_matched_entities(entities: list) -> list:
    """
    Убирает визуальные дубли на странице:
    1) склеивает одинаковые type+text, разбитые OCR на соседние блоки;
    2) удаляет вложенные/почти совпадающие дубли (например,
       «Иванов» внутри «Иванов Иван Иванович»).
    """
    if not entities:
        return entities

    groups: Dict[Tuple[str, str], list] = {}
    for entity in entities:
        key = (entity['type'], re.sub(r'\s+', ' ', entity['text'].strip().lower()))
        groups.setdefault(key, []).append(entity)

    merged: list = []
    for items in groups.values():
        items = sorted(items, key=lambda e: (e['bbox']['y'], e['bbox']['x']))
        current = items[0]
        for nxt in items[1:]:
            if (
                _boxes_on_same_line(current['bbox'], nxt['bbox'])
                or _bbox_iou(current['bbox'], nxt['bbox']) > 0.5
            ):
                current = {**current, 'bbox': _merge_boxes(current['bbox'], nxt['bbox'])}
                if len(nxt['text']) > len(current['text']):
                    current['text'] = nxt['text']
                    current['normal_form'] = nxt['normal_form']
            else:
                merged.append(current)
                current = nxt
        merged.append(current)

    result: list = []
    for entity in sorted(
        merged, key=lambda e: -(e['bbox']['w'] * e['bbox']['h'])
    ):
        text = entity['text'].strip().lower()
        is_duplicate = False
        for kept in result:
            kept_text = kept['text'].strip().lower()
            same_box = _box_contained(entity['bbox'], kept['bbox']) or _bbox_iou(
                entity['bbox'], kept['bbox']
            ) > 0.85
            if not same_box:
                continue
            if text == kept_text:
                is_duplicate = True
                break
            if entity['type'] == kept['type'] and (
                text in kept_text or kept_text in text
            ):
                is_duplicate = True
                break
        if not is_duplicate:
            result.append(entity)

    return result


def link_subject_money_pairs(entities: List[Entity], text: str) -> List[SubjectMoneyPair]:
    subjects = [e for e in entities if e.type == 'SUBJECT']
    money_entities = [e for e in entities if e.type.startswith('MONEY')]

    subjects.sort(key=lambda x: x.start_pos)
    money_entities.sort(key=lambda x: x.start_pos)

    # ГИБРИДНЫЙ АЛГОРИТМ
    if len(subjects) == len(money_entities) and len(subjects) > 0:
        final_pairs = []
        for i, subj in enumerate(subjects):
            money = money_entities[i]
            context_start = min(subj.start_pos, money.start_pos)
            context_end = max(subj.end_pos, money.end_pos) + 40
            distance = abs(money.start_pos - subj.end_pos)

            final_pairs.append(SubjectMoneyPair(
                subject=subj,
                money=money,
                distance=distance,
                context=text[context_start:context_end]
            ))
        return final_pairs

    final_pairs = []
    used_moneys = set()
    MAX_DISTANCE = 150

    for subj in subjects:
        best_money = None
        best_distance = 9999

        for money in money_entities:
            if id(money) in used_moneys:
                continue

            dist_forward = money.start_pos - subj.end_pos
            dist_backward = subj.start_pos - money.end_pos

            if 0 <= dist_forward <= MAX_DISTANCE and dist_forward < best_distance:
                best_money = money
                best_distance = dist_forward
            elif 0 <= dist_backward <= MAX_DISTANCE and dist_backward < best_distance:
                best_money = money
                best_distance = dist_backward

        if best_money is not None:
            used_moneys.add(id(best_money))
            context_start = min(subj.start_pos, best_money.start_pos)
            context_end = max(subj.end_pos, best_money.end_pos) + 40

            final_pairs.append(SubjectMoneyPair(
                subject=subj,
                money=best_money,
                distance=best_distance,
                context=text[context_start:context_end]
            ))
        else:
            final_pairs.append(SubjectMoneyPair(subject=subj, money=None, distance=None, context=None))

    return final_pairs

@app.post("/extract", response_model=NERResponse)
def extract(request: NERRequest):
    try:
        entities, case_info = extract_entities(request.text)
        subject_money_pairs = link_subject_money_pairs(entities, request.text)
        return NERResponse(entities=entities, subject_money_pairs=subject_money_pairs, case_info=case_info)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 8.1. УПРАВЛЕНИЕ СПРАВОЧНИКОМ NER
# ==========================================
class DictionaryEntryRequest(BaseModel):
    category: str
    phrase: str


class DictionaryEntryUpdateRequest(BaseModel):
    category: str
    old_phrase: str
    new_phrase: str


class DictionaryReplaceRequest(BaseModel):
    dictionary: Dict[str, List[str]]


@app.get("/api/v1/dictionary")
def get_dictionary():
    with DICTIONARY_LOCK:
        data = copy.deepcopy(dictionary)
    return dictionary_payload(data)


@app.post("/api/v1/dictionary/entries")
def add_dictionary_entry(payload: DictionaryEntryRequest):
    category = validate_category(payload.category)
    phrase = validate_phrase(payload.phrase)

    def mutate(data: Dict[str, List[str]]) -> None:
        phrases = data.setdefault(category, [])
        if find_phrase_index(phrases, phrase) is not None:
            raise HTTPException(
                status_code=409, detail="Такая фраза уже есть в этой категории"
            )
        phrases.append(phrase)

    data = update_dictionary(mutate)
    return dictionary_payload(data)


@app.put("/api/v1/dictionary/entries")
def update_dictionary_entry(payload: DictionaryEntryUpdateRequest):
    category = validate_category(payload.category)
    old_phrase = validate_phrase(payload.old_phrase)
    new_phrase = validate_phrase(payload.new_phrase)

    def mutate(data: Dict[str, List[str]]) -> None:
        phrases = data.get(category)
        if phrases is None:
            raise HTTPException(status_code=404, detail="Категория не найдена")
        index = find_phrase_index(phrases, old_phrase)
        if index is None:
            raise HTTPException(status_code=404, detail="Фраза не найдена")
        twin = find_phrase_index(phrases, new_phrase)
        if twin is not None and twin != index:
            raise HTTPException(
                status_code=409, detail="Такая фраза уже есть в этой категории"
            )
        phrases[index] = new_phrase

    data = update_dictionary(mutate)
    return dictionary_payload(data)


@app.delete("/api/v1/dictionary/entries")
def delete_dictionary_entry(category: str, phrase: str):
    category = validate_category(category)
    phrase = validate_phrase(phrase)

    def mutate(data: Dict[str, List[str]]) -> None:
        phrases = data.get(category)
        if not phrases:
            raise HTTPException(
                status_code=404, detail="Категория или фраза не найдены"
            )
        index = find_phrase_index(phrases, phrase)
        if index is None:
            raise HTTPException(status_code=404, detail="Фраза не найдена")
        phrases.pop(index)

    data = update_dictionary(mutate)
    return dictionary_payload(data)


@app.put("/api/v1/dictionary")
def replace_dictionary(payload: DictionaryReplaceRequest):
    cleaned: Dict[str, List[str]] = {}
    for category, phrases in payload.dictionary.items():
        cat = validate_category(category)
        bucket: List[str] = []
        for phrase in phrases or []:
            try:
                value = validate_phrase(phrase)
            except HTTPException:
                continue
            if find_phrase_index(bucket, value) is None:
                bucket.append(value)
        cleaned[cat] = bucket

    if not cleaned:
        raise HTTPException(status_code=400, detail="Справочник не может быть пустым")

    def mutate(data: Dict[str, List[str]]) -> None:
        data.clear()
        data.update(cleaned)

    data = update_dictionary(mutate)
    return dictionary_payload(data)


@app.post("/api/v1/dictionary/reload")
def reload_dictionary_endpoint():
    data = update_dictionary(lambda _: None, persist=False)
    return dictionary_payload(data)


# ==========================================
# 9. ТЕСТОВЫЙ ЭНДПОИНТ ДЛЯ ПРОВЕРКИ OCR
# ==========================================
import io
import pytesseract
from pdf2image import convert_from_bytes, pdfinfo_from_bytes
from PIL import Image
from fastapi import UploadFile, File

# ==========================================
# 9. ОСНОВНОЙ ЭНДПОИНТ ДЛЯ АНАЛИЗА ДОКУМЕНТОВ (OCR + NER)
# ==========================================
import base64
import uuid


MASKABLE_TYPES = {
    'NAME', 'PASSPORT', 'DATE', 'SUBJECT', 'INN', 'OGRN', 'KPP', 'BIK',
    'BANK_ACCOUNT'
}

MAX_PAGES = int(os.getenv("MAX_PAGES", "50"))
AUTO_ORIENT = os.getenv("AUTO_ORIENT", "true").lower() in {"1", "true", "yes", "on"}
AUTO_ORIENT_MIN_CONFIDENCE = float(os.getenv("AUTO_ORIENT_MIN_CONFIDENCE", "1.5"))


def _osd_number(text: str, key: str) -> float | None:
    match = re.search(rf"^{re.escape(key)}:\s*([0-9.]+)", text, re.MULTILINE)
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def auto_orient_image(image: Image.Image) -> tuple[Image.Image, int]:
    """Поворачивает страницу по данным Tesseract OSD. Возвращает угол поворота."""
    if not AUTO_ORIENT:
        return image, 0
    try:
        probe = image.copy()
        probe.thumbnail((2200, 2200), Image.Resampling.LANCZOS)
        probe = ImageOps.grayscale(probe)
        osd = pytesseract.image_to_osd(probe, config="--psm 0")
        rotate = _osd_number(osd, "Rotate")
        confidence = _osd_number(osd, "Orientation confidence") or 0.0
        if rotate in (90.0, 180.0, 270.0) and confidence >= AUTO_ORIENT_MIN_CONFIDENCE:
            angle = -int(rotate)
            return image.rotate(angle, expand=True, resample=Image.Resampling.BICUBIC), angle
    except Exception:
        pass
    return image, 0


def is_maskable(entity: Entity) -> bool:
    return entity.type in MASKABLE_TYPES or entity.type.startswith('MONEY')


def serialize_pairs(subject_money_pairs, matched_entities: list, page_number: int) -> list:
    pairs_for_json = []
    for pair in subject_money_pairs:
        if pair.money is None:
            continue

        subject_ids = [
            e["id"] for e in matched_entities
            if e["text"] == pair.subject.text and e["type"] == pair.subject.type
        ]
        money_ids = [
            e["id"] for e in matched_entities
            if e["text"] == pair.money.text and e["type"] == pair.money.type
        ]

        pairs_for_json.append({
            "page": page_number,
            "subject": {
                "ids": subject_ids,
                "type": pair.subject.type,
                "text": pair.subject.text,
                "normal_form": pair.subject.normal_form,
            },
            "money": {
                "ids": money_ids,
                "type": pair.money.type,
                "text": pair.money.text,
                "normal_form": pair.money.normal_form,
            },
            "context": pair.context if hasattr(pair, 'context') else None,
        })

    return pairs_for_json


def analyze_image(image: Image.Image, page_number: int) -> dict:
    """OCR + NER + привязка координат для одной страницы."""
    custom_config = r'--oem 3 --psm 6 -l rus+eng'
    data = pytesseract.image_to_data(
        image, config=custom_config, output_type=pytesseract.Output.DICT
    )

    ocr_blocks = []
    full_text_parts = []
    text_blocks: List[str] = []
    block_paragraphs: List[str] = []
    paragraph_lines: List[str] = []
    current_words: List[str] = []
    line_records: List[Tuple[int, int, int, int]] = []
    current_block = None
    current_par = None
    current_line = None

    def line_geometry() -> Tuple[int, int, int]:
        if not line_records:
            return 0, 0, 0
        top = min(record[1] for record in line_records)
        bottom = max(record[1] + record[3] for record in line_records)
        height = max(record[3] for record in line_records)
        return top, bottom, height

    def flush_line() -> None:
        if current_words:
            paragraph_lines.append(" ".join(current_words))
            current_words.clear()
        line_records.clear()

    def flush_paragraph() -> None:
        flush_line()
        if paragraph_lines:
            block_paragraphs.append("\n".join(paragraph_lines))
            paragraph_lines.clear()

    def flush_block() -> None:
        flush_paragraph()
        if block_paragraphs:
            text_blocks.append("\n\n".join(block_paragraphs))
            block_paragraphs.clear()

    for i in range(len(data['text'])):
        text = data['text'][i].strip()
        conf = int(data['conf'][i])
        if not text or conf <= 30:
            continue

        x = data['left'][i]
        y = data['top'][i]
        w = data['width'][i]
        h = data['height'][i]

        ocr_blocks.append({
            "text": text,
            "x": x,
            "y": y,
            "w": w,
            "h": h,
            "conf": conf,
        })
        full_text_parts.append(text)

        block_num = data['block_num'][i]
        par_num = data['par_num'][i]
        line_num = data['line_num'][i]

        if current_block is None:
            current_block, current_par, current_line = block_num, par_num, line_num
        elif block_num != current_block:
            flush_block()
            current_block, current_par, current_line = block_num, par_num, line_num
        elif par_num != current_par:
            flush_paragraph()
            current_par, current_line = par_num, line_num
        elif line_num != current_line:
            _, previous_bottom, previous_height = line_geometry()
            gap = y - previous_bottom
            visual_break = previous_bottom > 0 and gap > 0.8 * max(previous_height, h)
            flush_line()
            if visual_break:
                paragraph_lines.append("")
            current_line = line_num

        current_words.append(text)
        line_records.append((x, y, w, h))

    flush_block()
    page_text = "\n\n".join(text_blocks)
    full_text = " ".join(full_text_parts)

    ner_entities, _ = extract_entities(full_text)
    filtered_ner = [entity for entity in ner_entities if is_maskable(entity)]

    matched_entities = match_ner_to_ocr(filtered_ner, ocr_blocks, full_text)
    matched_entities = deduplicate_matched_entities(matched_entities)
    for entity in matched_entities:
        entity["page"] = page_number

    subject_money_pairs = link_subject_money_pairs(filtered_ner, full_text)
    pairs_for_json = serialize_pairs(subject_money_pairs, matched_entities, page_number)

    return {
        "entities": matched_entities,
        "subject_money_pairs": pairs_for_json,
        "entities_count": len(matched_entities),
        "text": page_text,
    }


def build_page_payload(image: Image.Image, page_number: int) -> dict:
    image, auto_rotation = auto_orient_image(image)
    try:
        result = analyze_image(image, page_number)
    except Exception as exc:
        result = {
            "entities": [],
            "subject_money_pairs": [],
            "entities_count": 0,
            "text": "",
            "error": str(exc),
        }

    buffered = io.BytesIO()
    image.save(buffered, format="JPEG", quality=90)
    img_base64 = f"data:image/jpeg;base64,{base64.b64encode(buffered.getvalue()).decode()}"

    result.update({
        "page": page_number,
        "width": image.width,
        "height": image.height,
        "image_base64": img_base64,
        "auto_rotation": auto_rotation,
    })
    return result


@app.post("/api/v1/documents/analyze")
async def analyze_document(file: UploadFile = File(...)):
    """
    Принимает PDF (все страницы) или изображение, распознаёт текст с координатами,
    находит конфиденциальные сущности через NER и возвращает результат постранично.
    """
    file_bytes = await file.read()
    filename = (file.filename or "document").lower()

    pages = []
    total_page_count = 0
    truncated = False

    try:
        if filename.endswith('.pdf'):
            info = pdfinfo_from_bytes(file_bytes)
            total_page_count = int(info.get("Pages", 0))
            if total_page_count <= 0:
                raise HTTPException(status_code=400, detail="PDF не содержит страниц")

            pages_to_process = min(total_page_count, MAX_PAGES)
            truncated = total_page_count > pages_to_process

            for page_number in range(1, pages_to_process + 1):
                try:
                    image = convert_from_bytes(
                        file_bytes, dpi=300, first_page=page_number, last_page=page_number
                    )[0].convert("RGB")
                except Exception as exc:
                    pages.append({
                        "page": page_number,
                        "width": 0,
                        "height": 0,
                        "image_base64": None,
                        "entities": [],
                        "subject_money_pairs": [],
                        "entities_count": 0,
                        "error": f"Не удалось отрисовать страницу: {exc}",
                    })
                    continue

                pages.append(build_page_payload(image, page_number))
        else:
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(file_bytes))).convert("RGB")
            total_page_count = 1
            pages.append(build_page_payload(image, 1))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Не удалось прочитать документ: {exc}")

    all_entities = [entity for page in pages for entity in page["entities"]]

    return {
        "document_id": str(uuid.uuid4()),
        "filename": file.filename,
        "page_count": len(pages),
        "total_page_count": total_page_count,
        "truncated": truncated,
        "pages": pages,
        "entities_count": len(all_entities),
    }


# Раздача фронтенда (index.html)
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def read_index():
    return FileResponse("static/index.html")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)

