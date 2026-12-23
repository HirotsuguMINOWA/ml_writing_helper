from __future__ import annotations

import html
import json
import re
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


class Scorm12Error(ValueError):
    """Raised when a Markdown quiz does not follow the supported format."""


_QUESTION_HEADING = re.compile(r"^##\s+(.+?)\s*$")
_TITLE_HEADING = re.compile(r"^#\s+(.+?)\s*$")
_OPTION = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s+([A-Z])(?:[.)])\s+(.+?)\s*$")
_CHECKBOX = re.compile(r"^\s*[-*+]\s+\[")
# Points suffix of a question heading: "## Question [5点]" / "[5 pt]" / "[2.5 points]" (full-width brackets too)
_POINTS_SUFFIX = re.compile(
    r"^(.*?)\s*[\[［]\s*(\d+(?:\.\d+)?)\s*(?:点|pts?|points?)\s*[\]］]\s*$", re.IGNORECASE
)
_FRONT_MATTER_LINE = re.compile(r"^\s*([A-Za-z_\u3040-\u30ff\u4e00-\u9fff]+)\s*[:：]\s*(.*?)\s*$")
_PASSING_KEYS = ("passing_score", "pass_score", "mastery_score", "合格点")
_SHOW_ANSWER_KEYS = ("show_answers", "show_answer", "正解表示")
_TRUE_WORDS = ("true", "yes", "on", "1", "はい", "する")
_FALSE_WORDS = ("false", "no", "off", "0", "いいえ", "しない")


def _render_inline(text: str) -> str:
    rendered = html.escape(text, quote=True)
    rendered = re.sub(r"`([^`]+)`", r"<code>\1</code>", rendered)
    rendered = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", rendered)
    rendered = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", rendered)
    return rendered


def _render_markdown(lines: list[str]) -> str:
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        if line.strip():
            current.append(_render_inline(line.strip()))
        elif current:
            paragraphs.append("<p>" + "<br>\n".join(current) + "</p>")
            current = []
    if current:
        paragraphs.append("<p>" + "<br>\n".join(current) + "</p>")
    return "\n".join(paragraphs)


def _split_front_matter(markdown_text: str) -> tuple[dict[str, str], list[str], int]:
    """Split an optional '---' front matter block off the top. Returns (settings, body lines, body offset)."""
    lines = markdown_text.splitlines()
    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    if start >= len(lines) or lines[start].strip() != "---":
        return {}, lines, 0
    settings: dict[str, str] = {}
    for index in range(start + 1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            return settings, lines[index + 1:], index + 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = _FRONT_MATTER_LINE.match(line)
        if not match:
            raise Scorm12Error(
                f"{index + 1}行目: 先頭の設定ブロック（---）内は 'キー: 値' の形式で記述し、--- で閉じてください"
            )
        settings[match.group(1).lower()] = match.group(2).strip("'\"")
    raise Scorm12Error("先頭の設定ブロック（---）が閉じられていません")


def _setting(settings: dict[str, str], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        if key in settings:
            return settings[key]
    return None


def _parse_settings(settings: dict[str, str]) -> tuple[float | None, bool]:
    passing_score: float | None = None
    raw_pass = _setting(settings, _PASSING_KEYS)
    if raw_pass is not None and raw_pass != "":
        try:
            passing_score = float(raw_pass.rstrip("%％"))
        except ValueError as exc:
            raise Scorm12Error(f"合格点は 0〜100 の数値で指定してください: {raw_pass}") from exc
        if not 0 <= passing_score <= 100:
            raise Scorm12Error(f"合格点は 0〜100 の数値で指定してください: {raw_pass}")
    show_answers = True
    raw_show = _setting(settings, _SHOW_ANSWER_KEYS)
    if raw_show is not None:
        if raw_show.lower() in _TRUE_WORDS:
            show_answers = True
        elif raw_show.lower() in _FALSE_WORDS:
            show_answers = False
        else:
            raise Scorm12Error(f"show_answers は true / false で指定してください: {raw_show}")
    return passing_score, show_answers


def _number(value: float) -> int | float:
    return int(value) if float(value).is_integer() else value


def parse_quiz(markdown_text: str, fallback_title: str = "Quiz") -> dict[str, object]:
    """Parse a single-choice quiz from H2 question headings and labeled checkboxes.

    Grading settings:
    - ``## Question [5点]`` (or ``[5pt]`` / ``[5 points]``) gives the question 5 points (default 1).
    - An optional front matter block at the top sets ``passing_score`` (0-100, percent)
      and ``show_answers`` (true/false, default true).
    """
    settings, body_lines, line_offset = _split_front_matter(markdown_text)
    passing_score, show_answers = _parse_settings(settings)
    title = fallback_title
    questions: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    body: list[str] = []
    options: list[dict[str, object]] = []

    def finish_question() -> None:
        nonlocal body, options, current
        if current is None:
            return
        if len(options) < 2:
            raise Scorm12Error(f"問題「{current['title']}」には選択肢が2つ以上必要です")
        correct = [option for option in options if option["correct"]]
        if len(correct) != 1:
            raise Scorm12Error(f"問題「{current['title']}」の正解は1つだけ指定してください")
        labels = [str(option["label"]) for option in options]
        if len(labels) != len(set(labels)):
            raise Scorm12Error(f"問題「{current['title']}」の選択肢ラベルが重複しています")
        current["prompt"] = _render_markdown(body)
        current["options"] = options
        current["answer"] = str(correct[0]["label"])
        questions.append(current)
        body = []
        options = []

    for line_number, line in enumerate(body_lines, start=line_offset + 1):
        title_match = _TITLE_HEADING.match(line)
        if title_match and current is None:
            title = title_match.group(1)
            continue
        question_match = _QUESTION_HEADING.match(line)
        if question_match:
            finish_question()
            heading = question_match.group(1)
            points = 1.0
            points_match = _POINTS_SUFFIX.match(heading)
            if points_match:
                heading = points_match.group(1).strip()
                points = float(points_match.group(2))
                if points <= 0:
                    raise Scorm12Error(f"{line_number}行目: 配点は 0 より大きい数値で指定してください")
                if not heading:
                    raise Scorm12Error(f"{line_number}行目: 問題の見出しがありません")
            current = {"title": heading, "points": _number(points)}
            continue
        if current is None:
            continue
        option_match = _OPTION.match(line)
        if option_match:
            options.append({
                "correct": option_match.group(1).strip().lower() == "x",
                "label": option_match.group(2),
                "text": option_match.group(3),
            })
        elif _CHECKBOX.match(line):
            raise Scorm12Error(f"{line_number}行目: 選択肢は '- [ ] A. 内容' の形式で記述してください")
        else:
            body.append(line)

    finish_question()
    if not questions:
        raise Scorm12Error("問題がありません。問題は '## 問題文' の見出しで開始してください")
    return {
        "title": title,
        "questions": questions,
        "passing_score": None if passing_score is None else _number(passing_score),
        "show_answers": show_answers,
    }


def _build_html(quiz: dict[str, object]) -> str:
    data = json.dumps(quiz, ensure_ascii=False).replace("<", "\\u003c").replace("&", "\\u0026")
    return '''<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>''' + html.escape(str(quiz["title"])) + '''</title>
<style>
body{font:16px/1.65 system-ui,sans-serif;max-width:850px;margin:2rem auto;padding:0 1rem;color:#202a33}
h1{font-size:1.6rem;border-bottom:2px solid #167d78;padding-bottom:.5rem}
fieldset{border:1px solid #aab7b6;border-radius:4px;margin:1.5rem 0;padding:1rem}
fieldset.is-correct{border-color:#176b3a;background:#f1f8f3}fieldset.is-wrong{border-color:#a22;background:#fbf1f1}
legend{font-weight:700;padding:0 .4rem}.points{font-weight:400;color:#56636b;font-size:.9rem}
.choice{display:block;padding:.35rem .5rem}.choice.answer{font-weight:700;color:#176b3a}
.feedback{margin:.5rem 0 0;font-weight:700}
button{font:inherit;padding:.55rem 1.2rem;background:#167d78;color:white;border:0;border-radius:3px;cursor:pointer}
button:disabled{background:#8aa;cursor:default}
#result{font-weight:700;margin:1rem 0}.correct{color:#176b3a}.incorrect{color:#a22}
</style>
</head>
<body>
<h1>''' + html.escape(str(quiz["title"])) + '''</h1>
<p id="info"></p>
<form id="quiz"></form>
<button id="submit" type="button">回答する</button>
<p id="result" role="status" aria-live="polite"></p>
<script id="quiz-data" type="application/json">''' + data + '''</script>
<script>
(() => {
  const quiz = JSON.parse(document.getElementById('quiz-data').textContent);
  const form = document.getElementById('quiz');
  const result = document.getElementById('result');
  const submitButton = document.getElementById('submit');
  const startedAt = Date.now();
  const questionStartedAt = [];
  const totalPoints = quiz.questions.reduce((sum, question) => sum + question.points, 0);
  let api = null;
  let initialized = false;
  let finished = false;
  let submitted = false;
  function findApi(win) {
    for (let depth = 0; win && depth < 10; depth++) {
      try {
        if (win.API) return win.API;
        if (win === win.parent) break;
        win = win.parent;
      } catch (_) {
        break;
      }
    }
    try { if (window.opener) return findApi(window.opener); } catch (_) {}
    return null;
  }
  function getValue(key) {
    return initialized && api ? String(api.LMSGetValue(key) || '') : '';
  }
  function setValue(key, value) {
    if (initialized && api) api.LMSSetValue(key, String(value));
  }
  function commit() {
    if (initialized && api) api.LMSCommit('');
  }
  function timespan(elapsedMs) {
    const elapsedSeconds = Math.max(0, elapsedMs) / 1000;
    const hours = Math.floor(elapsedSeconds / 3600);
    const minutes = Math.floor(elapsedSeconds % 3600 / 60);
    const seconds = elapsedSeconds % 60;
    return String(hours).padStart(4, '0') + ':' + String(minutes).padStart(2, '0') + ':' + seconds.toFixed(2).padStart(5, '0');
  }
  function clockTime(date) {
    return [date.getHours(), date.getMinutes(), date.getSeconds()].map(n => String(n).padStart(2, '0')).join(':');
  }
  function round2(value) {
    return Math.round(value * 100) / 100;
  }
  function grade(answers) {
    let earned = 0;
    let correctCount = 0;
    const results = quiz.questions.map((question, index) => {
      const correct = answers[index] === question.answer;
      if (correct) { earned += question.points; correctCount++; }
      return correct;
    });
    const score = totalPoints > 0 ? round2(earned / totalPoints * 100) : 0;
    const passed = quiz.passing_score === null || score >= quiz.passing_score;
    return { results, earned: round2(earned), correctCount, score, passed };
  }
  function showResult(answers, graded) {
    quiz.questions.forEach((question, index) => {
      const fieldset = form.children[index];
      fieldset.classList.add(graded.results[index] ? 'is-correct' : 'is-wrong');
      fieldset.querySelectorAll('input').forEach(input => {
        input.checked = input.value === answers[index];
        input.disabled = true;
        if (quiz.show_answers && input.value === question.answer) input.parentElement.classList.add('answer');
      });
      const feedback = document.createElement('p');
      feedback.className = 'feedback ' + (graded.results[index] ? 'correct' : 'incorrect');
      feedback.textContent = graded.results[index]
        ? '正解 (+' + question.points + '点)'
        : '不正解' + (quiz.show_answers ? '（正解: ' + question.answer + '）' : '');
      fieldset.appendChild(feedback);
    });
    let text = '得点: ' + graded.score + '点 / 100点（' + graded.earned + ' / ' + totalPoints + '点、'
      + graded.correctCount + ' / ' + quiz.questions.length + '問正解）';
    if (quiz.passing_score !== null) text += ' … ' + (graded.passed ? '合格' : '不合格');
    result.textContent = text;
    result.className = graded.passed ? 'correct' : 'incorrect';
    submitButton.disabled = true;
    submitted = true;
  }
  function finish() {
    if (!initialized || !api || finished) return;
    finished = true;
    setValue('cmi.core.session_time', timespan(Date.now() - startedAt));
    setValue('cmi.core.exit', submitted ? '' : 'suspend');
    commit();
    api.LMSFinish('');
  }

  api = findApi(window);
  if (api) initialized = String(api.LMSInitialize('')) === 'true';

  const info = document.getElementById('info');
  info.textContent = '全' + quiz.questions.length + '問（' + totalPoints + '点満点、100点に換算）'
    + (quiz.passing_score !== null ? '／合格点: ' + quiz.passing_score + '点' : '');

  quiz.questions.forEach((question, index) => {
    questionStartedAt[index] = Date.now();
    const fieldset = document.createElement('fieldset');
    const legend = document.createElement('legend');
    legend.textContent = (index + 1) + '. ' + question.title + ' ';
    const points = document.createElement('span');
    points.className = 'points';
    points.textContent = '(' + question.points + '点)';
    legend.appendChild(points);
    fieldset.appendChild(legend);
    if (question.prompt) {
      const prompt = document.createElement('div');
      prompt.innerHTML = question.prompt;
      fieldset.appendChild(prompt);
    }
    question.options.forEach(option => {
      const label = document.createElement('label');
      label.className = 'choice';
      const input = document.createElement('input');
      input.type = 'radio'; input.name = 'q' + index; input.value = option.label;
      label.append(input, document.createTextNode(' ' + option.label + '. ' + option.text));
      fieldset.appendChild(label);
    });
    form.appendChild(fieldset);
  });

  // Re-entry in the same attempt: restore the submitted answers instead of grading again.
  let restored = null;
  try {
    const saved = JSON.parse(getValue('cmi.suspend_data') || 'null');
    if (saved && Array.isArray(saved.answers) && saved.answers.length === quiz.questions.length) restored = saved.answers;
  } catch (_) {}
  if (restored) {
    showResult(restored, grade(restored));
  } else if (initialized) {
    const status = getValue('cmi.core.lesson_status');
    if (status === 'not attempted' || status === '') setValue('cmi.core.lesson_status', 'incomplete');
    commit();
  }

  submitButton.addEventListener('click', () => {
    if (submitted) return;
    const checked = quiz.questions.map((_, index) => form.querySelector('input[name="q' + index + '"]:checked'));
    if (checked.some(answer => !answer)) {
      result.textContent = 'すべての問題に回答してください。'; result.className = 'incorrect'; return;
    }
    const answers = checked.map(answer => answer.value);
    const graded = grade(answers);
    const now = new Date();
    quiz.questions.forEach((question, index) => {
      const prefix = 'cmi.interactions.' + index + '.';
      setValue(prefix + 'id', 'q' + (index + 1));
      setValue(prefix + 'time', clockTime(now));
      setValue(prefix + 'type', 'choice');
      setValue(prefix + 'correct_responses.0.pattern', question.answer);
      setValue(prefix + 'weighting', question.points);
      setValue(prefix + 'student_response', answers[index]);
      setValue(prefix + 'result', graded.results[index] ? 'correct' : 'wrong');
      setValue(prefix + 'latency', timespan(now.getTime() - questionStartedAt[index]));
    });
    setValue('cmi.core.score.min', 0);
    setValue('cmi.core.score.max', 100);
    setValue('cmi.core.score.raw', graded.score);
    setValue('cmi.core.lesson_status', quiz.passing_score === null ? 'completed' : (graded.passed ? 'passed' : 'failed'));
    setValue('cmi.suspend_data', JSON.stringify({ answers }));
    commit();
    showResult(answers, graded);
  });
  window.addEventListener('pagehide', finish);
  window.addEventListener('beforeunload', finish);
})();
</script>
</body>
</html>
'''


def build_scorm12_package(source_path: Path, output_path: Path) -> Path:
    """Create a SCORM 1.2 ZIP package from a Markdown single-choice quiz."""
    try:
        markdown_text = source_path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise Scorm12Error(f"入力ファイルを読み込めません: {exc}") from exc
    quiz = parse_quiz(markdown_text, fallback_title=source_path.stem)
    identifier = f"quiz-{uuid.uuid4().hex}"
    title = escape(str(quiz["title"]))
    passing_score = quiz.get("passing_score")
    mastery = "" if passing_score is None else f"\n        <adlcp:masteryscore>{passing_score}</adlcp:masteryscore>\n      "
    manifest = f'''<?xml version="1.0" encoding="UTF-8"?>
<manifest identifier="{identifier}" version="1.0"
 xmlns="http://www.imsproject.org/xsd/imscp_rootv1p1p2"
 xmlns:adlcp="http://www.adlnet.org/xsd/adlcp_rootv1p2"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
 xsi:schemaLocation="http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd">
  <metadata><schema>ADL SCORM</schema><schemaversion>1.2</schemaversion></metadata>
  <organizations default="org-1">
    <organization identifier="org-1"><title>{title}</title>
      <item identifier="item-1" identifierref="resource-1"><title>{title}</title>{mastery}</item>
    </organization>
  </organizations>
  <resources>
    <resource identifier="resource-1" type="webcontent" adlcp:scormtype="sco" href="index.html">
      <file href="index.html" />
    </resource>
  </resources>
</manifest>
'''
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("imsmanifest.xml", manifest)
        package.writestr("index.html", _build_html(quiz))
    return output_path