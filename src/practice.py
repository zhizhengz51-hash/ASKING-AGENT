"""原文选词题。在同类术语间选干扰项，缺少选项时跳过该题。"""
import random
import re

_GROUPS = [line.split() for line in (
    "招标人 投标人 评标委员会 招标代理机构 中标人 中标候选人 评标专家",
    "发包人 承包人 监理人 分包人 设计人 造价工程师 项目经理",
    "业主 承包商 监理工程师 分包商 材料供应商",
    "委托人 咨询人 鉴定人 第三人 项目负责人 委托人代表",
    "招标文件 投标文件 中标通知书 评标报告 资格预审文件 招标公告 投标邀请书 工程量清单",
    "投标保证金 履约保证金 预付款 工程款 违约金 质量保证金 暂列金额",
    "签约合同价 合同价格 投标报价 招标控制价 专业工程暂估价 全费用单价",
    "投标截止时间 投标有效期 计划开工日期 工期 缺陷责任期 保修期",
    "招投标 公开招标 邀请招标 自行招标 资格审查 资格预审 资格后审",
    "施工合同 设计合同 监理合同 劳务供应合同 采购合同",
    "现场签证 工期索赔 费用索赔 竣工验收 工程变更 工程结算",
    "调解 和解 仲裁 诉讼",
    "合同管理 合同策划 合同谈判 合同后评价 合同交底",
    "投标报价策略 多方案报价法 不平衡报价法 突然降价法 最低评标价法 综合评估法",
    "不可抗力 合同违约 工程延期 设计变更",
)]
_GROUP = {word: group for group in _GROUPS for word in group}
_TERM = re.compile("|".join(sorted(_GROUP, key=len, reverse=True)))
_DEFINITION = re.compile(r"^(?:所谓)?“?([\u4e00-\u9fff]{2,10}?)”?，?(?:是指|指的是|又称|就是指)")
_RULE = re.compile(r"(?<![响供适])应当?|须|不得|有权|负责|可以|可分为|分为|属于|称为|禁止|包括|不予|也无效|具有")
_SKIP = re.compile(
    r"[_$%×=\\+|：:【】\[\]…①-⑳]|详见|[见如从][图表]|不妥|本案例|万元|这类|该部分|上述|是否|规定正确|事件\s*\d|"
    r"[\u4e00-\u9fff] [\u4e00-\u9fff]|([\u4e00-\u9fff]{2})\1|^(?:造成|此|这|该|其|因此|所以|例如|另外|此外|同时|但|某|由于|问题|上述|前述|然而)"
)


def _candidates(chunks):
    for chunk in chunks:
        if chunk.get("chunk_type") == "table" or chunk.get("chunk_id") is None:
            continue
        if re.match(r"\[(背景|案例)|试题|习题|学习目标", chunk.get("topic", "")):
            continue
        for sentence in re.split(r"(?<=[。！？])|\n+", chunk["content"]):
            s = re.sub(r"^\s*(?:\d+[.）]|[（(]\d+[)）])?\s*", "", sentence.strip())
            if not 19 <= len(s) <= 108 or not s.endswith("。") or _SKIP.search(s):
                continue
            if not re.match(r"[\u4e00-\u9fff《“]", s) or s.count("“") != s.count("”"):
                continue
            definition = _DEFINITION.match(s)
            if definition:
                word = definition[1]
                if not re.search(r"的|已经|一般|主要|应当|必须|可以|^而", word) and s.count(word) == 1:
                    yield 3, word, s, chunk["chunk_id"]
                continue
            for match in _TERM.finditer(s):
                word = match.group()
                if s.count(word) != 1:
                    continue
                before, after = s[:match.start()], s[match.end():]
                if not before and re.match(r"是|就是|属于|包括|分为|指|即|可分为", after):
                    yield 2, word, s, chunk["chunk_id"]
                elif _RULE.search(s) and (not before or before.endswith(
                    ("由", "因", "，", "通知", "退还其", "禁止", "支付", "编制", "提供", "采用", "根据", "按照")
                )):
                    yield 1, word, s, chunk["chunk_id"]


def make_quiz(chunks, count=5):
    """新教材可使用同一批原文中定义的概念作备选。"""
    candidates = list(_candidates(chunks))
    terms = {word for score, word, *_ in candidates if score == 3}
    candidates.sort(key=lambda item: item[0] + random.uniform(0, 1.8), reverse=True)
    questions, answers, used = [], set(), set()
    for _, word, sentence, chunk_id in candidates:
        if len(questions) >= count:
            break
        prompt = sentence.replace(word, "____")
        if word in answers or sentence in used or prompt in used:
            continue
        pool = [w for w in _GROUP.get(word, terms)
                if w not in sentence and word not in w and w not in word]
        if len(pool) < 3:
            continue
        choices = random.sample(pool, 3)
        correct = random.randrange(4)
        choices.insert(correct, word)
        questions.append(dict(prompt=prompt, choices=choices, correct=correct, chunk_id=chunk_id))
        answers.add(word)
        used.update([sentence, prompt])
    return questions
