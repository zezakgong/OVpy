"""打包机本地参数解析 → 扁平 JSON。

逻辑整合自仓库根目录的 打包机广告参数配置2.py，函数加 dkj_ 前缀。

和另外两套的区别（所以输出形状完全不同）：
    ov_ads  → 分组数组，每组一个 group id + 若干 placement
    mi_ads  → {msg, data:{ad_type_slots:{8 个 section}}}
    dkj_ads → 扁平的键值对，一个渠道一个字段，没有分组概念

渠道比另两套多一个 appicad（topon / pangle 三套都有）。
"""

import json

from .textutil import is_kv_line, split_kv

# section 标题白名单。'ad surge' 带空格是原脚本里的写法，一并留着。
DKJ_SECTION_KEYWORDS = {'topon', 'pangle', 'appicad', 'ad surge'}

# 渠道内的 "应用ID" / "App Key" → 顶层字段名
DKJ_APP_KEYS = {
    'topon': {'应用ID': 'toponAppId', 'App Key': 'toponAppKey'},
    'pangle': {'应用ID': 'pangleAppId'},
    'appicad': {'应用ID': 'appicadAppId'},
}

# 渠道内的广告位名 → 加渠道前缀（topon_横幅 / pangle_原生横幅 / topon_内部插屏 等）。两行格式和同行格式共用一张表。
DKJ_AD_NAMES = ('外部插屏', '外部激励', '内部激励', '横幅', '原生横幅', '内部插屏')

# 模板里的固定值；输入里给了同名 key 就用输入的
DKJ_DEFAULT_API_TRACE_PWD = 'xmpgjklexmpgjkle'
DKJ_DEFAULT_RESOURCE_B = 'Organic'


def _is_id_line(line):
    """两行格式的第二行：单独一行写 ID：xxx。

    按 split_kv 出来的 key 比对，不看字面前缀 —— 写成「id : xxx」（冒号前带
    空格）时前缀判断会失手，导致这行既不算 ID、又被当成"下一行是 key：value"
    从而把上面的广告名误判成 section 标题，顺手清掉当前渠道。
    """
    return is_kv_line(line) and split_kv(line)[0].lower() == 'id'


def _map_key(key, section):
    """把渠道内的 key 翻译成解析结果里用的名字。"""
    if not section:
        return key
    if key in DKJ_APP_KEYS.get(section, ()):
        return DKJ_APP_KEYS[section][key]
    if key in DKJ_AD_NAMES:
        return '%s_%s' % (section, key)
    return key


def dkj_parse_config(text):
    """整段文本 → (解析结果 dict, 警告 list)。

    同 打包机广告参数配置2.py 的两处关键行为：
      1. 认得出 section 标题（自己这行没冒号、下一行有冒号且不是 ID：…）
      2. section 标题认不出来就清空当前 section —— 否则后面的 应用ID / 外部插屏
         会被错误地挂到上一个渠道头上（这个 bug 曾经把 pangleAppId 冲掉过）
    """
    lines = text.strip().split('\n')
    result = {}
    warnings = []
    section = ''
    i = 0

    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue

        nxt = lines[i + 1].strip() if i + 1 < len(lines) else ''

        # ---- section 标题 ----
        if (nxt and not is_kv_line(line) and is_kv_line(nxt)
                and not _is_id_line(nxt)):
            name = line.lower()
            if name in DKJ_SECTION_KEYWORDS:
                section = name
            else:
                if section:
                    warnings.append(
                        '第 %d 行的 section 标题「%s」没认出来，已清空当前渠道'
                        '（原为 %s）。它下面那些 应用ID / 外部插屏 不会再被算到'
                        '%s 头上。' % (i + 1, line, section, section))
                section = ''
            i += 1
            continue

        # ---- 同行格式：key：value ----
        if is_kv_line(line):
            key, value = split_kv(line)
            result[_map_key(key, section)] = value
            i += 1
            continue

        # ---- 两行格式：广告名单独一行，ID：xxx 在下一行 ----
        if _is_id_line(nxt):
            key, value = split_kv(nxt)
            result[_map_key(line, section)] = value
            i += 2
            continue

        i += 1

    return result, warnings


def dkj_build_json(config):
    """解析结果 → 打包机要的那份扁平 JSON。"""
    package = config.get('包名', '')
    return {
        'toponAppId': config.get('toponAppId', ''),
        'toponAppKey': config.get('toponAppKey', ''),
        'pangleAppId': config.get('pangleAppId', ''),
        'pangleInter': config.get('pangle_内部插屏', ''),
        'pangleBanner': config.get('pangle_横幅', ''),
        'pangleNativeBanner': config.get('pangle_原生横幅', ''),
        'adNativeBanner': config.get('topon_原生横幅', ''),
        'adBanner': config.get('topon_横幅', ''),
        'adInter': config.get('topon_内部插屏', ''),
        'adReward': config.get('topon_内部激励', ''),
        'apiTracePwd': config.get('apiTracePwd') or DKJ_DEFAULT_API_TRACE_PWD,
        'adxAction': '%s.service' % package if package else '',
        'resourceB': config.get('resourceB') or DKJ_DEFAULT_RESOURCE_B,
        'eventToken': config.get('eventToken', ''),
        'adjustToken': config.get('adjust', ''),
    }


def _single_id_list(value):
    val = (value or '').strip()
    return [val] if val else []


def dkj_build_aad_config(config):
    """解析结果 → A 面广告配置（AADConfig）字典，空 ID 输出空数组 []。"""
    return {
        'adInter': {
            'enabled': False,
            'minSec': 60,
            'maxSec': 180,
        },
        'adBanner': {
            'enabled': False,
            'count': 1,
            'refreshSec': 30,
            'mode': 'banner',
            'marginDp': [-1, -1, -1, -1],
            'toponBannerIds': _single_id_list(config.get('topon_横幅', '')),
            'toponNativeIds': _single_id_list(config.get('topon_原生横幅', '')),
            'pangleBannerIds': _single_id_list(config.get('pangle_横幅', '')),
            'pangleNativeIds': _single_id_list(config.get('pangle_原生横幅', '')),
        },
    }


def dkj_format_aad_config_fragment(config):
    """输出不带最外层 {} 的 "AADConfig": { ... } JSON 片段，方便直接粘贴进配置。"""
    cfg = dkj_build_aad_config(config)
    inter = cfg['adInter']
    banner = cfg['adBanner']
    lines = [
        '"AADConfig": {',
        '  "adInter": {',
        f'    "enabled": {json.dumps(inter["enabled"])},',
        f'    "minSec": {inter["minSec"]},',
        f'    "maxSec": {inter["maxSec"]}',
        '  },',
        '  "adBanner": {',
        f'    "enabled": {json.dumps(banner["enabled"])},',
        f'    "count": {banner["count"]},',
        f'    "refreshSec": {banner["refreshSec"]},',
        f'    "mode": {json.dumps(banner["mode"])},',
        f'    "marginDp": {json.dumps(banner["marginDp"])},',
        f'    "toponBannerIds": {json.dumps(banner["toponBannerIds"], ensure_ascii=False)},',
        f'    "toponNativeIds": {json.dumps(banner["toponNativeIds"], ensure_ascii=False)},',
        f'    "pangleBannerIds": {json.dumps(banner["pangleBannerIds"], ensure_ascii=False)},',
        f'    "pangleNativeIds": {json.dumps(banner["pangleNativeIds"], ensure_ascii=False)}',
        '  }',
        '}',
    ]
    return '\n'.join(lines)


def dkj_summary_lines(config):
    """解析结果按渠道分组展示，一眼看出哪个 key 归到了哪个渠道。"""
    lines = ['-' * 62, '已识别字段（%d 个）' % len(config), '-' * 62]
    sections = [s for s in ('topon', 'pangle', 'appicad') if any(
        k.startswith(s + '_') or k.startswith(s + 'App') for k in config)]
    for name in sections:
        lines.append('【%s】' % name)
        for key, value in config.items():
            if key.startswith(name + '_') or key.startswith(name + 'App'):
                lines.append('  %-22s %s' % (key, value))
        lines.append('')

    others = [(k, v) for k, v in config.items()
              if not any(k.startswith(s) for s in DKJ_SECTION_KEYWORDS)]
    if others:
        lines.append('【通用】')
        for key, value in others:
            lines.append('  %-22s %s' % (key, value))
    return lines


def dkj_pipeline(text):
    """文本 → {'panes': [...], 'warnings': [...], 'package': str}（与另两套同形状）。"""
    config, warnings = dkj_parse_config(text)

    if not config:
        warnings.append('一个字段都没解析出来 —— 检查一下是不是漏了「包名：xxx」'
                        '这种 key：value 的行。')
    elif '包名' not in config:
        warnings.append('没读到「包名」，adxAction 留空了（正常是「<包名>.service」）。')

    return {
        'panes': [
            ('最终 JSON',
             json.dumps(dkj_build_json(config), ensure_ascii=False, indent=4)),
            ('已识别字段', '\n'.join(dkj_summary_lines(config))),
            ('A面广告配置', dkj_format_aad_config_fragment(config)),
            ('警告', '\n\n'.join('%d. %s' % (i, m)
                                 for i, m in enumerate(warnings, 1))
             if warnings else '无'),
        ],
        'warnings': warnings,
        'package': config.get('包名', ''),
        'notice': '',
    }