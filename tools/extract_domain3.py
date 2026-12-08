"""One-time extraction of the reviewed workbook layout; never reads answer/score cells.

Run with a Python interpreter providing openpyxl. Outputs private import candidates,
not files in the published question-bank directory. No workbook writes occur.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

import openpyxl

# Proposed keys derived from explanation column C, not response column B.
# Keep row-level provenance so an instructor can review each interpretation.
KEYS = {
    2: ('B', 'Explanation explicitly identifies B / Section 503.'),
    7: ('B', 'Explanation explicitly identifies B / private businesses and public accommodations.'),
    12: ('A', 'Explanation explicitly identifies A / WCAG 2.0 AA.'),
    17: ('B', 'Explanation describes programs receiving federal assistance, matching choice B.'),
    22: ('ABD', 'Explanation explicitly lists A, B, D.'),
    27: ('C', 'Explanation explicitly identifies C.'),
    32: ('B', 'Explanation says Title 2, matching Title II in choice B.'),
    37: ('B', 'Explanation starts False; generated choices are A=True and B=False.'),
    38: ('C', 'Explanation explicitly identifies C / Part 6.'),
    43: ('B', 'Explanation says Universal Design, matching B.'),
    48: ('B', 'Explanation says Part 4, matching B.'),
    53: ('B', 'Explanation excludes sidewalks, matching B.'),
    58: ('D', 'Explanation explicitly identifies D / OFCCP.'),
    63: ('C', 'Explanation says user-adjustable settings, matching C.'),
    68: ('B', 'Explanation explicitly identifies B. This is a source proposal, not a verified correct answer.'),
    73: ('C', 'Explanation describes telecom equipment, matching C.'),
    78: ('C', 'Explanation explicitly identifies C / office equipment.'),
    83: ('B', 'Explanation explicitly identifies B / telecom hardware.'),
    88: ('C', 'Explanation explicitly identifies C; claimed scope overlap needs review.'),
    93: ('D', 'Explanation explicitly identifies D; kiosk classification needs review.'),
    98: ('B', 'Explanation explicitly identifies B; proposed distinction needs review.'),
}

FLAGS = {
    12: 'Check the edition and wording: alignment with WCAG 2.0 does not by itself mean that AA is the only conformance level.',
    27: 'Check this description against Part 1 Common Guidelines; universal design principles and terminology may be an imprecise description.',
    32: 'The explanation is narrower than the question: review the focus on websites, and correct the original spelling before publication.',
    68: 'Review/rewrite the answer choices. The explanation is too absolute: Article 4(4) allows national requirements for the built environment of covered services, and not every digital kiosk is necessarily in scope.',
    88: 'Verify whether both standards apply to the particular fax device. The explanation asserts overlap without establishing the relevant scope provisions.',
    93: 'Verify kiosk classification from actual standards scope. Scanning and printing alone do not establish that Part 5 is the single correct answer.',
    98: 'Verify/rewrite the claimed real-time versus task-based distinction. The official part titles identify telecommunications equipment versus office equipment, not that general dividing rule.',
}

SOURCES = [
    ('JIS part titles / scope orientation', 'https://www.nict.go.jp/info-barrierfree/jis/frame/index.html'),
    ('EAA Article 4(4) and product/service scope', 'https://eur-lex.europa.eu/legal-content/EN/ALL/?uri=CELEX%3A32019L0882'),
]


def extract(workbook_path):
    workbook = openpyxl.load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[-1]
        if sheet.title != 'Domain3Quiz1':
            raise ValueError('Unexpected last worksheet; review the extraction mapping before proceeding.')
        # Fetch ONLY A and C. Never use B (responses) or D (scores) to identify questions or keys.
        prompts = {index: row[0].value for index, row in enumerate(sheet.iter_rows(min_col=1, max_col=1), 1)}
        explanations = {index: row[0].value for index, row in enumerate(sheet.iter_rows(min_col=3, max_col=3), 1)}
        questions, provenance = [], []
        for row, value in prompts.items():
            if row == 1 or value is None or str(value).strip() == 'Total':
                continue
            value = str(value).strip()
            option = re.fullmatch(r'([A-E])\.\s+(.+)', value, re.DOTALL)
            if option:
                if not questions:
                    raise ValueError(f'Choice without question at row {row}.')
                questions[-1]['choices'].append({'id': option[1], 'text': option[2]})
                continue
            if row not in KEYS or not isinstance(explanations.get(row), str):
                raise ValueError(f'Unmapped question or missing explanation at row {row}.')
            key, basis = KEYS[row]
            original = explanations[row]
            prefix = 'DRAFT: Proposed answer derived from the source explanation; instructor approval is pending.'
            if row in FLAGS:
                prefix += ' REVIEW REQUIRED: ' + FLAGS[row]
            q = dict(id=f'd3q{len(questions)+1:03d}', domain='Domain 3', sourceSheet=sheet.title,
                     question=value, choices=[], correctAnswers=list(key),
                     questionType='multi' if len(key) > 1 else 'single',
                     explanation=prefix + '\n\nOriginal explanation: ' + original)
            if row == 37:
                q['choices'] = [{'id': 'A', 'text': 'True'}, {'id': 'B', 'text': 'False'}]
            questions.append(q)
            provenance.append(dict(id=q['id'], row=row, proposedAnswers=list(key), basis=basis,
                                   originalExplanation=original, reviewNote=FLAGS.get(row)))
        if len(questions) != len(KEYS):
            raise ValueError('Question count differs from the reviewed row mapping.')
        return dict(quizId='domain3Quiz1', domain='Domain 3', sourceFile=workbook_path.name,
                    questionCount=len(questions), questions=questions), provenance
    finally:
        workbook.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook', type=Path)
    parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'import_candidates')
    args = parser.parse_args()
    before = hashlib.sha256(args.workbook.read_bytes()).hexdigest()
    bank, provenance = extract(args.workbook)
    assert hashlib.sha256(args.workbook.read_bytes()).hexdigest() == before
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'domain3Quiz1.json').write_text(json.dumps(bank, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    lines = [
        'DOMAIN 3 IMPORT CANDIDATE — INSTRUCTOR REVIEW REQUIRED',
        'Source: ' + args.workbook.name + ', last sheet Domain3Quiz1, columns A and C only.',
        'Workbook SHA-256: ' + before,
        'The source workbook was not modified. Filled-in answers and scores were not read or copied.',
        '21 questions: 19 ordinary single-choice, 1 true/false, 1 select-all.',
        'True/false choices were added as A=True and B=False because the sheet has no choice rows for that question.',
        'Question text and choice wording are preserved apart from outer whitespace and choice-letter separation.',
        'Explanations retain the source text, preceded by visible draft/review notices.',
        'All keys are proposals inferred from explanations, not a fully fact-checked or approved answer key.',
        'Seven questions have specific review flags. No content is published or added to the live catalog.',
        'The importer validates structure, not accuracy. Its private-draft restriction is the publication safeguard.',
        '', 'TARGETED REFERENCES (not a complete factual audit):',
    ]
    for label, url in SOURCES:
        lines.extend([label, url])
    for p in provenance:
        lines.extend(['', f"{p['id']} — source row {p['row']} — proposed key {', '.join(p['proposedAnswers'])}",
                      'Basis: ' + p['basis'], 'Original explanation: ' + p['originalExplanation'],
                      'Review: ' + (p['reviewNote'] or 'No specific ambiguity flagged; instructor approval is still pending.')])
    (args.output / 'domain3Quiz1-review.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'Extracted {len(bank["questions"])} questions; {len(FLAGS)} specific review flags. Outputs: {args.output}')


if __name__ == '__main__':
    main()
