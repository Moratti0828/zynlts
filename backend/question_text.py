"""Render public question text identically for model prompts and blind review.

Match only known editorial templates at the end of a task. Keep the frozen
source untouched and never use the answer, kind, dimension or question ID.
"""
import re


# Whether to abstain is a rule for every item, in both reading and control
# conditions. An item-specific reminder would itself give away the decision.
_REFUSAL = re.compile(
    r"(?<=？)若(?:正文不足|正文不能确定|文本不足以确定|不能)，请拒答。$"
    r"|(?<=\?) Abstain if the (?:passage|excerpt) does not "
    r"(?:establish both|determine (?:it|them|the (?:number|fraction|cost|individual award)))\.$"
)

# The general short-answer rule is shared. Redundant requests for the entity
# already specified in the stem otherwise identify answerable questions.
_SHORT = re.compile(
    r"(?<=？)只写(?:省名|型号|方法名称|名称|案例名|城市名|正文中的名称|剖面名称|电流类别|产物名|"
    r"缩写|所名|号码|文件名|气体类别|收入类型|能源名称)。$"
    r"|(?<=\?) Give (?:only (?:its name|that name|the (?:(?:center|tool|county|reservoir) name|"
    r"source|title|abbreviation|name))|the (?:month|group|fund name|council name|town|university|"
    r"company|base name|programme name|group's name) only)\.$"
)

# Keep substantive formatting constraints, including precision and units, in
# the stem. Other suffixes (e.g. restrictions on which list to count) survive.
_CONSTRAINTS = {
    "？只写化学式，省略空格。": "（化学式，省略空格）？",
    "? Give its abbreviation.": " (abbreviation only)?",
    "? Give only its full name or abbreviation.": " (full name or abbreviation)?",
    "? Give its full name or acronym only.": " (full name or acronym)?",
    "? Give the date only.": " (date only)?",
    "? Use the phrase in the passage.": " (use the phrase in the passage)?",
}
_ZH_NUMBER = re.compile(r"？answer(只?写(?:数值|数字|差额|该基数|数量))，unit写“([^”\n]+)”。$")
_EN_NUMBER = re.compile(
    r'([?.]) Write (?:only )?the (number(?: in millions)?|difference|sum|year|average)'
    r'(?: in answer)? and (?:use )?unit="([^"\n]+)"\.$'
)


def public_prompt(prompt: str) -> str:
    """Return the visible stem. Unknown wording is left alone."""
    prompt = prompt.replace("the2026 prize", "the 2026 prize").replace("other2026 prize", "other 2026 prize")
    for suffix, replacement in _CONSTRAINTS.items():
        if prompt.endswith(suffix):
            return prompt.removesuffix(suffix) + replacement
    if match := _ZH_NUMBER.search(prompt):
        return prompt[:match.start()] + f"（{match[1]}，单位“{match[2]}”）？"
    if match := _EN_NUMBER.search(prompt):
        return prompt[:match.start()] + f' ({match[2]}, unit="{match[3]}"){match[1]}'
    return _SHORT.sub("", _REFUSAL.sub("", prompt))


def public_options(question: dict) -> dict:
    """JSON object order is not covered by the bank hash. Render a single label order."""
    return dict(sorted((question.get("options") or {}).items()))


def ordered_question(question):
    """Preserve the original stem for the operator and use the model's display order."""
    return {**question, "options": public_options(question)} if question.get("options") else question


def public_task(question: dict) -> str:
    """Use the same visible text and label order as the new blind forms."""
    task = public_prompt(question["prompt"])
    if question.get("options"):
        task += "\n" + "\n".join(k + ". " + v for k, v in public_options(question).items())
    return task
