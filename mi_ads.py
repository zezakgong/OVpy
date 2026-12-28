"""打包机（小米）参数解析：输出 5 项基础参数 + 8 section 广告位 JSON。

逻辑整合自仓库里的 小米广告参数配置.py，函数加 mi_ 前缀以免和 ov_ads 冲突。

另外负责"策略配置模板"：把上面那份广告位 JSON 的 data 填进
strategy_template.json 的 adIds.data，组合成一份能直接粘到后台的完整 JSON。
模板存在同目录的 strategy_template.json 里，界面上可以直接改并存回去。
"""
import json
import os
import re

from .paths_config import MI_STRATEGY_TEMPLATE_FILE
from .textutil import header_like, is_kv_line, split_kv

# 策略配置模板：界面里可编辑，改完「保存模板」就写回这个文件
# （实际路径在 paths_config.py）
TEMPLATE_PATH = MI_STRATEGY_TEMPLATE_FILE

MI_OUTPUT_KEYS = {
    'appid':  'appId',
    'adjust': 'adjustId',
    '域名':    'host',
}

MI_SECTION_KEYWORDS = {'topon', 'pangle', 'admob'}

# 各 section 对应的事件字段（ID 列表会同时填进这些数组）
MI_SECTION_EVENTS = {
    'banner':              ['banner_loadingFinish'],
    'box':                 [],
    'interstitial':        ['interstitial_btn_times', 'interstitial_main',
                            'interstitial_startgame'],
    'outsideInterstitial': ['outside_Interstitial'],
    'native':              ['native_btn_times', 'native_interstitial_video_close'],
    'native_banner':       ['native_banner'],
    'reward_video':        ['incentive_auto_timeCount', 'incentive_main',
                            'incentive_startgame', 'incentive_video'],
    'splash_screen':       [],
}

# 默认 EPrice（按 section 内位置 0/1/2/...）
MI_DEFAULT_EPRICES = {
    'banner':              ['600'],
    'interstitial':        ['600', '200'],
    'outsideInterstitial': ['200'],
    'native':              ['800', '800', '800'],
    'native_banner':       ['800', '600', '200'],
    'reward_video':        ['600', '200'],
}

# 中文广告名 → section 映射规则（顺序敏感：先命中先归类）
MI_CLASSIFY_RULES = (
    ('激励', 'reward_video'),
    ('横幅', 'banner'),
    ('开屏', 'splash_screen'),
)


def mi_classify(name, category_hint=None):
    """按中文名归类到 section。返回 (section, 是否靠猜的)。

    section 为 None 表示这是分类提示行（如"原生banner"），不是广告位。
    """
    if category_hint == 'native_banner' and name.startswith('原生'):
        return 'native_banner', False

    for prefix, section in MI_CLASSIFY_RULES:
        if name.startswith(prefix):
            return section, False

    if name.startswith('原生banner') or name.startswith('原生 banner'):
        return None, False            # 分类提示行，本身不是广告位

    if name.startswith('原生'):
        return 'native', False

    if name.startswith('splash'):
        return 'splash_screen', False

    if name.startswith('插屏'):
        m = re.match(r'^插屏(\d*)$', name)
        if m and m.group(1) and int(m.group(1)) >= 3:
            return 'outsideInterstitial', False
        return 'interstitial', False

    # 原脚本在这里兜底塞进 interstitial；这里标记为"靠猜的"以便提示用户
    return 'interstitial', True


def mi_parse_config(text):
    """解析整段输入，返回 (base, ads_list, warnings)。

    base:     基础参数 JSON 的 5 项字段
    ads_list: [{name, id, eprice, section, guessed}]
    warnings: 解析过程中的提示（未识别的广告名等）
    """
    lines = text.split('\n')
    base = {'appId': '', 'adjustId': '', 'host': '',
            'topOnAppId': '', 'topOnAppKey': ''}
    ads_list = []
    warnings = []
    in_section = None
    pending_name = None
    category_hint = None

    i = 0
    # 每一行的"下一个非空行"，用来认出没被认出来的段落标题
    nxt_of = {}
    nxt = ''
    for k in range(len(lines) - 1, -1, -1):
        nxt_of[k] = nxt
        if lines[k].strip():
            nxt = lines[k].strip()

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        # 段落标识
        if line.lower() in MI_SECTION_KEYWORDS and not is_kv_line(line):
            in_section = line.lower()
            pending_name = None
            i += 1
            continue

        if line.lower() == 'end':
            break

        # 认不出来的段落标题 —— 清掉当前渠道，否则它下面的 应用ID 会被算到上一个
        # 渠道头上（理由见 textutil.header_like）
        if header_like(line, nxt_of[i]):
            if in_section:
                warnings.append(
                    '第 %d 行的段落标题「%s」没认出来（可用：%s），已清空当前'
                    '渠道（%s）—— 它下面的应用ID / 广告位不会再被算到 %s 头上。'
                    % (i + 1, line, '、'.join(sorted(MI_SECTION_KEYWORDS)),
                       in_section, in_section))
            in_section = None
            pending_name = None
            i += 1
            continue

        if is_kv_line(line):
            key, value = split_kv(line)
            lk = key.lower()

            if in_section == 'topon' and key == '应用ID':
                base['topOnAppId'] = value
                pending_name = None
                i += 1
                continue
            if in_section == 'topon' and lk == 'app key':
                base['topOnAppKey'] = value
                pending_name = None
                i += 1
                continue
            if lk in MI_OUTPUT_KEYS:
                base[MI_OUTPUT_KEYS[lk]] = value
                pending_name = None
                i += 1
                continue

            # 广告位行：广告名 → ID：xxx（下一行可选 EPrice：xxx）
            if pending_name is not None and lk == 'id':
                eprice = ''
                consumed = 1
                if i + 1 < len(lines):
                    nxt = lines[i + 1].strip()
                    nsep = '：' if '：' in nxt else ':'
                    if nxt.lower().startswith('eprice' + nsep):
                        eprice = nxt.split(nsep, 1)[1].strip()
                        consumed = 2
                section, guessed = mi_classify(pending_name, category_hint)
                if section is not None:
                    ads_list.append({'name': pending_name, 'id': value,
                                     'eprice': eprice, 'section': section,
                                     'guessed': guessed})
                    if guessed:
                        warnings.append('广告名「%s」不在已知规则里（激励/横幅/插屏/'
                                        '原生/开屏），已按插屏处理' % pending_name)
                pending_name = None
                i += consumed
                continue

            if lk in ('eprice', 'id'):    # 游离的 EPrice / 无名 ID，忽略
                pending_name = None
                i += 1
                continue

            pending_name = None           # 包名 / 链接 / 隐私政策 等，不进 JSON
            i += 1
            continue

        # 不带冒号的单行 —— 广告名或分类提示
        if line.startswith('原生banner') or line.startswith('原生 banner'):
            category_hint = 'native_banner'
            pending_name = None
        else:
            pending_name = line
        i += 1

    if not ads_list:
        warnings.append('没有识别到任何广告位 —— 检查广告名是否写在单独一行、'
                        '其下一行是否为「ID：xxx」')
    return base, ads_list, warnings


def mi_build_bucket(section_name):
    events = MI_SECTION_EVENTS.get(section_name, [])
    bucket = {ev: [] for ev in events}
    bucket['tagIdGroup'] = []
    if section_name not in ('box', 'splash_screen'):
        bucket['tagIdGroupEprice'] = []
    return bucket


def mi_build_ad_json(ads_list):
    buckets = {name: mi_build_bucket(name) for name in MI_SECTION_EVENTS}
    section_indices = {}

    for ad in ads_list:
        s = ad['section']
        ad_id = ad['id']
        bucket = buckets[s]
        idx = section_indices.get(s, 0)

        for ev in MI_SECTION_EVENTS[s]:
            bucket[ev].append(ad_id)
        bucket['tagIdGroup'].append(ad_id)

        if 'tagIdGroupEprice' in bucket:
            if ad['eprice']:
                bucket['tagIdGroupEprice'].append(ad['eprice'])
            else:
                defaults = MI_DEFAULT_EPRICES.get(s, [])
                if idx < len(defaults):
                    bucket['tagIdGroupEprice'].append(defaults[idx])
                elif defaults:
                    bucket['tagIdGroupEprice'].append(defaults[-1])
                else:
                    bucket['tagIdGroupEprice'].append('')
        section_indices[s] = idx + 1

    return {
        "msg": "success",
        "data": {
            "adPlan": "360",
            "ad_type_slots": buckets,
            "region": None,
        },
    }


def mi_summary_lines(base, ads_list):
    """广告位识别结果的可读摘要。"""
    lines = ['-' * 60, '广告位识别结果（%d 个）' % len(ads_list), '-' * 60]
    if not ads_list:
        lines.append('（空）')
        return lines
    lines.append('%-14s %-10s %-22s %s' % ('广告名', 'section', 'ID', 'EPrice'))
    for ad in ads_list:
        eprice = ad['eprice'] or '(默认)'
        lines.append('%-14s %-10s %-22s %s'
                     % (ad['name'], ad['section'], ad['id'], eprice))
    return lines


# ==========================================================================
# 策略配置模板
# ==========================================================================

def load_template():
    """读模板文件，返回 (文本, 错误信息)。

    错误信息为空表示读到了。文件不存在或 JSON 坏了都不抛异常 —— 界面要能
    继续用，只是把问题显示出来，让人自己去修或恢复默认。
    """
    try:
        with open(TEMPLATE_PATH, 'r', encoding='utf-8') as fh:
            text = fh.read()
    except FileNotFoundError:
        return '', ('找不到模板文件 %s —— 点「恢复默认」重建一份。'
                    % TEMPLATE_PATH)
    except OSError as exc:
        return '', '读模板失败：%s' % exc

    try:
        json.loads(text)
    except ValueError as exc:
        return text, '模板不是合法 JSON：%s（保存时会拦下来）' % exc
    return text, ''


def save_template(text):
    """把模板写回文件。返回错误信息，空串表示成功。

    存之前先 json.loads 校验：模板是手改的，一个逗号打错就存进去的话，
    下次打开工具直接加载不出来了，先在这里拦一道。
    """
    try:
        json.loads(text)
    except ValueError as exc:
        return '模板不是合法 JSON，没保存：%s' % exc
    try:
        # 先写临时文件再替换，避免写到一半断电把模板弄成半截
        tmp = TEMPLATE_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(text)
        os.replace(tmp, TEMPLATE_PATH)
    except OSError as exc:
        return '保存失败：%s' % exc
    return ''


def fill_strategy_template(template_text, ad_data):
    """把广告位 data 填进模板的 adIds.data。

    返回 (组合好的 JSON 文本, 警告列表)。
    模板解析不了时不给一份坏 JSON，而是退化成只输出 adIds 片段 ——
    至少还能复制到后台去。
    """
    warnings = []
    ad_data = ad_data or {}

    if not template_text.strip():
        return json.dumps({'adIds': {'data': ad_data}},
                          ensure_ascii=False, indent=4), warnings

    try:
        tpl = json.loads(template_text)
    except ValueError as exc:
        warnings.append('策略配置模板不是合法 JSON（%s），只输出了 adIds 部分。'
                        % exc)
        return json.dumps({'adIds': {'data': ad_data}},
                          ensure_ascii=False, indent=4), warnings

    if not isinstance(tpl, dict):
        warnings.append('策略配置模板的顶层不是对象（是 %s），只输出了 adIds 部分。'
                        % type(tpl).__name__)
        return json.dumps({'adIds': {'data': ad_data}},
                          ensure_ascii=False, indent=4), warnings

    # adIds 可能整个没有，也可能没有 data —— 都补上，别让用户手工搭结构
    ad_ids = tpl.get('adIds')
    if not isinstance(ad_ids, dict):
        warnings.append('模板里没有 adIds 对象，已新建一个。')
        ad_ids = {}
    ad_ids['data'] = ad_data
    tpl['adIds'] = ad_ids

    return json.dumps(tpl, ensure_ascii=False, indent=4), warnings


def mi_pipeline(text, template_text=''):
    """文本 → (基础参数 JSON, 广告位 JSON, 策略配置 JSON, 摘要行, 警告)

    template_text 为空时自动从 strategy_template.json 读。
    「策略配置 JSON」= 模板的 adIds.data 填上广告位 data 后的完整 JSON。
    """
    base, ads_list, warnings = mi_parse_config(text)

    if not (template_text or '').strip():
        template_text, err = load_template()
        if err:
            warnings.insert(0, err)

    ad_json = mi_build_ad_json(ads_list)
    combined, fill_warnings = fill_strategy_template(template_text,
                                                    ad_json.get('data'))

    return {
        'panes': [
            ('基础参数 JSON', json.dumps(base, ensure_ascii=False, indent=4)),
            ('广告位 JSON', json.dumps(ad_json, ensure_ascii=False, indent=4)),
            ('策略配置 JSON', combined),
            ('广告位识别', '\n'.join(mi_summary_lines(base, ads_list))),
            ('警告', '\n\n'.join('%d. %s' % (i, w)
                                 for i, w in enumerate(warnings, 1))
             if warnings else '无'),
        ],
        'warnings': warnings + fill_warnings,
        'package': '',
        'alert': '',
        'notice': '',
    }
