"""打包机（小米）参数解析：输出 6 项基础参数 JSON + 策略配置 JSON。

从输入文本中解析基础字段（appId / adjustId / host / topOnAppId / topOnAppKey / pangleAppId）
以及 topon、pangle 两个渠道的广告位 ID（开屏 / 激励 / 插屏 / 横幅 / 原生banner），
填进 strategy_template.json 的 adIds 与 pangleAdIds，组合成完整的后台配置 JSON。
"""
import json
import os
import re

from .paths_config import MI_STRATEGY_TEMPLATE_FILE
from .textutil import header_like, is_kv_line, split_kv

# 策略配置模板：界面里可编辑，改完「保存模板」就写回这个文件
TEMPLATE_PATH = MI_STRATEGY_TEMPLATE_FILE

MI_OUTPUT_KEYS = {
    'appid':  'appId',
    'adjust': 'adjustId',
    '域名':    'host',
}

MI_SECTION_KEYWORDS = {'topon', 'pangle', 'admob'}

# 中文广告名 → 归类标识（顺序敏感：先命中先归类）
MI_CLASSIFY_RULES = (
    ('激励', 'reward_video'),
    ('横幅', 'banner'),
    ('开屏', 'splash_screen'),
)

# 归类标识 → adIds / pangleAdIds 字段映射（单值字段）
_SINGLE_AD_FIELDS = {
    'splash_screen': 'splashId',
    'reward_video':  'rewardId',
    'interstitial':  'interstitialId',
    'banner':        'bannerId',
}


def mi_classify(name, category_hint=None):
    """按中文名归类广告位。返回 (section, 是否靠猜的)。

    section 为 None 表示这是分类提示行（如"原生banner"），不是广告位。
    """
    if name.startswith('原生banner') or name.startswith('原生 banner'):
        return None, False

    if category_hint == 'native_banner' and name.startswith('原生'):
        return 'native_banner', False

    for prefix, section in MI_CLASSIFY_RULES:
        if name.startswith(prefix):
            return section, False

    if name.startswith('原生'):
        return 'native', False

    if name.startswith('splash'):
        return 'splash_screen', False

    if name.startswith('插屏'):
        return 'interstitial', False

    return 'interstitial', True


def mi_parse_config(text):
    """解析整段输入，返回 (base, ads_list, warnings)。

    base:     基础参数 JSON 的 6 项字段
    ads_list: [{channel, name, id, section, guessed}]
    warnings: 解析过程中的提示（未识别的广告名或渠道标题等）
    """
    lines = text.split('\n')
    base = {
        'appId': '',
        'adjustId': '',
        'host': '',
        'topOnAppId': '',
        'topOnAppKey': '',
        'pangleAppId': '',
    }
    ads_list = []
    warnings = []
    in_section = None
    pending_name = None
    category_hint = None

    # 每一行的"下一个非空行"，用来认出没被认出来的段落标题
    nxt_of = {}
    nxt = ''
    for k in range(len(lines) - 1, -1, -1):
        nxt_of[k] = nxt
        if lines[k].strip():
            nxt = lines[k].strip()

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        # 段落标识（切换渠道时必须清掉 pending_name 和 category_hint，防止跨渠道串类）
        if line.lower() in MI_SECTION_KEYWORDS and not is_kv_line(line):
            in_section = line.lower()
            pending_name = None
            category_hint = None
            i += 1
            continue

        if line.lower() == 'end':
            break

        # 认不出来的段落标题 —— 清掉当前渠道，避免其下的 应用ID 被算到上一个渠道
        if header_like(line, nxt_of[i]):
            if in_section:
                warnings.append(
                    '第 %d 行的段落标题「%s」没认出来（可用：%s），已清空当前'
                    '渠道（%s）—— 它下面的应用ID / 广告位不会再被算到 %s 头上。'
                    % (i + 1, line, '、'.join(sorted(MI_SECTION_KEYWORDS)),
                       in_section, in_section))
            in_section = None
            pending_name = None
            category_hint = None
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
            if in_section == 'pangle' and key == '应用ID':
                base['pangleAppId'] = value
                pending_name = None
                i += 1
                continue
            if lk in MI_OUTPUT_KEYS:
                base[MI_OUTPUT_KEYS[lk]] = value
                pending_name = None
                i += 1
                continue

            # 广告位行：广告名 → ID：xxx（下一行可选 EPrice：xxx，忽略即可）
            if pending_name is not None and lk == 'id':
                consumed = 1
                if i + 1 < len(lines):
                    nxt_line = lines[i + 1].strip()
                    nsep = '：' if '：' in nxt_line else ':'
                    if nxt_line.lower().startswith('eprice' + nsep):
                        consumed = 2
                section, guessed = mi_classify(pending_name, category_hint)
                if section is not None:
                    if not section.startswith('native'):
                        category_hint = None
                    ads_list.append({
                        'channel': in_section or 'topon',
                        'name': pending_name,
                        'id': value,
                        'section': section,
                        'guessed': guessed,
                    })
                    if guessed:
                        warnings.append('广告名「%s」不在已知规则里（激励/横幅/插屏/'
                                        '原生/开屏），已按插屏处理' % pending_name)
                pending_name = None
                i += consumed
                continue

            if lk in ('eprice', 'id'):
                pending_name = None
                i += 1
                continue

            # 同行格式或带尾部冒号的两行格式：如「开屏：xxx」或「开屏：\nID：xxx」
            if in_section in ('topon', 'pangle'):
                if key.startswith('原生banner') or key.startswith('原生 banner'):
                    category_hint = 'native_banner'
                    pending_name = None
                    i += 1
                    continue
                section, guessed = mi_classify(key, category_hint)
                if section is not None and not guessed:
                    if value:
                        if not section.startswith('native'):
                            category_hint = None
                        ads_list.append({
                            'channel': in_section,
                            'name': key,
                            'id': value,
                            'section': section,
                            'guessed': False,
                        })
                        pending_name = None
                    else:
                        if not key.startswith('原生'):
                            category_hint = None
                        pending_name = key
                    i += 1
                    continue

            pending_name = None
            i += 1
            continue

        # 不带冒号的单行 —— 广告名或分类提示
        if line.startswith('原生banner') or line.startswith('原生 banner'):
            category_hint = 'native_banner'
            pending_name = None
        else:
            if not line.startswith('原生'):
                category_hint = None
            pending_name = line
        i += 1

    if not ads_list:
        warnings.append('没有识别到任何广告位 —— 检查广告名是否写在单独一行、'
                        '其下一行是否为「ID：xxx」')
    return base, ads_list, warnings


def mi_build_channel_ad_ids(ads_list, channel):
    """把指定渠道（topon / pangle）的广告位列表汇总成 adIds / pangleAdIds 对象。"""
    result = {
        'splashId': '',
        'rewardId': '',
        'interstitialId': '',
        'bannerId': '',
        'nativeBannerIds': [],
    }
    for ad in ads_list:
        if ad.get('channel') != channel:
            continue
        section = ad['section']
        ad_id = ad['id']
        if section in _SINGLE_AD_FIELDS:
            field = _SINGLE_AD_FIELDS[section]
            if not result[field]:
                result[field] = ad_id
        elif section == 'native_banner':
            result['nativeBannerIds'].append(ad_id)
    return result


def mi_summary_lines(base, ads_list):
    """广告位识别结果的可读摘要。"""
    lines = ['-' * 60, '广告位识别结果（%d 个）' % len(ads_list), '-' * 60]
    if not ads_list:
        lines.append('（空）')
        return lines
    lines.append('%-10s %-14s %-15s %s' % ('渠道', '广告名', '归类', 'ID'))
    for ad in ads_list:
        lines.append('%-10s %-14s %-15s %s'
                     % (ad.get('channel', ''), ad['name'], ad['section'], ad['id']))
    return lines


# ==========================================================================
# 策略配置模板
# ==========================================================================

def load_template():
    """读模板文件，返回 (文本, 错误信息)。"""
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
    """把模板写回文件。返回错误信息，空串表示成功。"""
    try:
        json.loads(text)
    except ValueError as exc:
        return '模板不是合法 JSON，没保存：%s' % exc
    try:
        tmp = TEMPLATE_PATH + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(text)
        os.replace(tmp, TEMPLATE_PATH)
    except OSError as exc:
        return '保存失败：%s' % exc
    return ''


def fill_strategy_template(template_text, ad_ids, pangle_ad_ids):
    """把 TopOn adIds 和 Pangle pangleAdIds 填进策略配置模板。

    返回 (组合好的 JSON 文本, 警告列表)。
    """
    warnings = []
    ad_ids = ad_ids or {}
    pangle_ad_ids = pangle_ad_ids or {}

    if not template_text.strip():
        return json.dumps({'adIds': ad_ids, 'pangleAdIds': pangle_ad_ids},
                          ensure_ascii=False, indent=4), warnings

    try:
        tpl = json.loads(template_text)
    except ValueError as exc:
        warnings.append('策略配置模板不是合法 JSON（%s），只输出了广告位部分。' % exc)
        return json.dumps({'adIds': ad_ids, 'pangleAdIds': pangle_ad_ids},
                          ensure_ascii=False, indent=4), warnings

    if not isinstance(tpl, dict):
        warnings.append('策略配置模板的顶层不是对象（是 %s），只输出了广告位部分。'
                        % type(tpl).__name__)
        return json.dumps({'adIds': ad_ids, 'pangleAdIds': pangle_ad_ids},
                          ensure_ascii=False, indent=4), warnings

    tpl['adIds'] = ad_ids
    tpl['pangleAdIds'] = pangle_ad_ids

    return json.dumps(tpl, ensure_ascii=False, indent=4), warnings


def mi_pipeline(text, template_text=''):
    """文本 → (基础参数 JSON, 策略配置 JSON, 广告位识别, 警告)。"""
    base, ads_list, warnings = mi_parse_config(text)

    if not (template_text or '').strip():
        template_text, err = load_template()
        if err:
            warnings.insert(0, err)

    ad_ids = mi_build_channel_ad_ids(ads_list, 'topon')
    pangle_ad_ids = mi_build_channel_ad_ids(ads_list, 'pangle')
    combined, fill_warnings = fill_strategy_template(
        template_text, ad_ids, pangle_ad_ids
    )

    return {
        'panes': [
            ('基础参数 JSON', json.dumps(base, ensure_ascii=False, indent=4)),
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
