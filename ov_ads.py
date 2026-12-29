"""海外 OV 广告参数解析：按包名读 csv，输出 placements JSON。"""

import csv
import json
import os

from .paths_config import AD_CSV_DIR
from .textutil import header_like, is_kv_line, split_kv

# Adsurge 广告配置 csv 所在目录，按包名找同名文件
# （实际值在 paths_config.py，换机器时改那里）
CSV_DIR = AD_CSV_DIR

# csv 中需要填充的格式
CSV_FORMAT_INTERSTITIAL = 'interstitial'
CSV_FORMAT_REWARDED = 'rewarded'

# (group id, Ad format)：105 / 106 两组的取值来源只有 csv
CSV_GROUPS = ((105, CSV_FORMAT_INTERSTITIAL), (106, CSV_FORMAT_REWARDED))

# (group id, Ad unit, Ad format)：bidding 两组，Ad unit 与 Ad format 都要对上
CSV_BIDDING_GROUPS = (
    (107, 'Adsurge_of_bidding', CSV_FORMAT_INTERSTITIAL),
    (108, 'Adsurge_ro_bidding', CSV_FORMAT_REWARDED),
)

# bidding 的 Ad unit 单独归 107 / 108，不再混进 105 / 106 的分档
CSV_BIDDING_UNITS = {unit.lower() for _, unit, _ in CSV_BIDDING_GROUPS}

# 段落标识（单独一行、不带冒号）
SECTION_KEYWORDS = {'topon', 'pangle', 'adsurge'}

# 段落标识的常见别名 —— 同一个渠道的不同叫法，避免用户写了"穿山甲"就被当成
# 普通行，下面的 pangle 广告位全被算到上一个渠道头上
SECTION_ALIASES = {'穿山甲': 'pangle'}

# 渠道段内需要精确匹配的广告位名称（同名即取，不做前缀/模糊匹配）
SECTION_ADS = {
    ('topon', '外部插屏'): 100,
    ('topon', '外部激励'): 101,
    ('pangle', '外部插屏'): 103,
    ('pangle', '外部激励'): 104,
}

# 两套渠道用的广告位名是一样的，拆出来给解析器判断"这行是广告名还是段落标题"
SECTION_AD_NAMES = tuple(sorted({name for _, name in SECTION_ADS}))

# Adsurge 段分档名 → csv 的 Ad format 值
ADSURGE_FORMAT_PREFIX = (
    ('外部插屏', CSV_FORMAT_INTERSTITIAL),
    ('外部激励', CSV_FORMAT_REWARDED),
)


# --------------------------------------------------------------------------
# 模板
# --------------------------------------------------------------------------

def make_placement(ad_unit_id):
    """单个 placement；ad_unit_id 统一转成字符串，与模板占位符类型一致。"""
    return {
        "id": str(ad_unit_id),
        "num": 10000,
        "totalNum": 0,
        "initNum": 0,
        "apk": "",
        "cd": 0,
        "cdMin": 0,
        "cdMax": 0,
        "select": True,
        "nextPlacement": "",
        "triggerMask": 3,
    }


def make_group(group_id, ad_unit_ids):
    return {
        "id": group_id,
        "num": 10000,
        "placements": [make_placement(a) for a in ad_unit_ids],
    }


# ==========================================================================
# 输入解析
# ==========================================================================

def parse_config(text):
    """解析整段输入。

    返回：
      {
        'package':  包名,
        'link':     链接,
        'kv':       顶层单行字段（appId / adjust / 域名 / 隐私政策 ...）,
        'sections': {'topon': {'应用ID': ..., 'App Key': ...},
                     'pangle': {...}, 'adsurge': {...}},
        'ads':      {'topon': {'外部插屏': id, ...}, 'pangle': {...},
                     'adsurge': {'外部插屏-兜底': id, ...}},
        'warnings': [str, ...],   # 解析过程中的问题（如段落标题没认出来）
      }
    """
    package = ''
    link = ''
    kv = {}
    warnings = []
    sections = {name: {} for name in SECTION_KEYWORDS}
    ads = {name: {} for name in SECTION_KEYWORDS}

    in_section = None
    pending_name = None   # 上一行是不带冒号的广告名，等下一行的 "ID：xxx"

    lines = text.split('\n')
    # 每一行的"下一个非空行" —— 广告名和 ID 之间夹了空行也能正确认成两行格式
    nxt_of = {}
    nxt = ''
    for i in range(len(lines) - 1, -1, -1):
        nxt_of[i] = nxt
        if lines[i].strip():
            nxt = lines[i].strip()

    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if not line:
            continue
        if line.lower() == 'end':
            break

        # 段落标识
        low = line.lower()
        if not is_kv_line(line):
            name = low if low in SECTION_KEYWORDS else SECTION_ALIASES.get(low)
            if name:
                in_section = name
                pending_name = None
                continue

            # 认不出来的段落标题 —— 必须把当前渠道清掉，理由见 textutil.header_like
            if header_like(line, nxt_of[i]):
                if in_section:
                    warnings.append(
                        '第 %d 行的段落标题「%s」没认出来（可用：%s），已清空当前'
                        '渠道（%s）—— 它下面的广告位不会再被算到 %s 头上。'
                        % (i + 1, line, '、'.join(sorted(SECTION_KEYWORDS)),
                           in_section, in_section))
                in_section = None
                pending_name = None
                continue

        if is_kv_line(line):
            key, value = split_kv(line)
            lk = key.lower()

            # 两行式广告：广告名 + "ID：xxx"
            if lk == 'id':
                if pending_name is not None and in_section is not None:
                    ads[in_section][pending_name] = value
                pending_name = None
                continue

            pending_name = None

            # 渠道段内的应用ID / App Key
            if in_section is not None:
                if in_section == 'topon' and key in ('应用ID', 'App Key'):
                    sections['topon'][key] = value
                    continue
                if in_section in ('pangle', 'adsurge') and key == '应用ID':
                    sections[in_section][key] = value
                    continue
                # 同行式广告：pangle 段里的 "外部插屏：xxx"，等价于两行格式
                if key in SECTION_AD_NAMES:
                    ads[in_section][key] = value
                    continue

            # 其余顶层字段
            if key == '包名':
                package = value
            elif key == '链接':
                link = value
            else:
                kv[key] = value
            continue

        # 不带冒号的单行 —— 广告名，如 "外部插屏" / "外部激励-0.5"
        pending_name = line

    return {
        'package': package,
        'link': link,
        'kv': kv,
        'sections': sections,
        'ads': ads,
        'warnings': warnings,
    }


# ==========================================================================
# csv 读取与核对
# ==========================================================================

def _norm_header(name):
    return name.replace('﻿', '').strip().lower()


def _read_csv_text(path):
    """按常见编码依次尝试读取，gb18030 覆盖面最广，latin-1 兜底不会抛错。"""
    with open(path, 'rb') as f:
        raw = f.read()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030', 'latin-1'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def read_adsurge_csv(package):
    """读取 <AD_CSV_DIR>/<包名>.csv，返回按 Ad format 和 Ad unit 分组的 ID。

    返回：
      {
        'exists':   是否找到文件,
        'path':     实际读取的路径,
        'by_format': {'interstitial': [...], 'rewarded': [...], 其它: [...]},
                    # 不含 bidding 专用 Ad unit，供 105 / 106 使用
        'by_unit':   {(Ad unit 小写, Ad format): [...]},
                    # bidding 专用 Ad unit，供 107 / 108 使用
        'status':   csv 里出现的全部 Status 值（便于发现非 active 的广告位）,
        'rows':     有效数据行数,
      }
    """
    result = {
        'exists': False,
        'path': os.path.join(CSV_DIR, '%s.csv' % package),
        'app_id': '',
        'app_name': '',
        'by_format': {},
        'by_unit': {},
        'status': [],
        'rows': 0,
    }
    if not package or not os.path.isfile(result['path']):
        return result

    result['exists'] = True
    reader = csv.DictReader(_read_csv_text(result['path']).splitlines())
    if not reader.fieldnames:
        return result

    # 表头做归一化，容忍大小写/空格差异
    fields = {_norm_header(h): h for h in reader.fieldnames}
    fmt_col = fields.get('ad format')
    id_col = fields.get('ad unit id')
    unit_col = fields.get('ad unit')
    status_col = fields.get('status')
    app_id_col = (fields.get('app id') or fields.get('appid')
                  or fields.get('app_id') or fields.get('app-id'))
    app_name_col = (fields.get('app name') or fields.get('appname')
                    or fields.get('app_name') or fields.get('app-name'))
    if fmt_col is None or id_col is None:
        return result

    app_id = ''
    app_name = ''
    statuses = []
    for row in reader:
        if not app_id and app_id_col:
            app_id = (row.get(app_id_col) or '').strip()
        if not app_name and app_name_col:
            app_name = (row.get(app_name_col) or '').strip()
        fmt = (row.get(fmt_col) or '').strip().lower()
        unit = (row.get(id_col) or '').strip()
        if not fmt or not unit:
            continue
        result['rows'] += 1
        if status_col is not None:
            st = (row.get(status_col) or '').strip()
            if st:
                statuses.append(st)
        name = (row.get(unit_col) or '').strip().lower() if unit_col else ''
        if name in CSV_BIDDING_UNITS:
            bucket = result['by_unit'].setdefault((name, fmt), [])
        else:
            bucket = result['by_format'].setdefault(fmt, [])
        if unit not in bucket:          # 去重，保持 csv 行序
            bucket.append(unit)

    result['app_id'] = app_id
    result['app_name'] = app_name
    result['status'] = sorted(set(statuses))
    return result


def adsurge_input_ids(ads):
    """把输入里 Adsurge 段的分档 ID 按 Ad format 归类，用于和 csv 交叉核对。

    返回 (by_format, unmatched)：unmatched 是无法归类的分档名（命名与
    "外部插屏-*" / "外部激励-*" 不一致），显式返回以便提示，避免"看着核对
    通过、其实根本没参与核对"。
    """
    by_format = {CSV_FORMAT_INTERSTITIAL: [], CSV_FORMAT_REWARDED: []}
    unmatched = []
    for name, unit in ads.get('adsurge', {}).items():
        base = name.split('-', 1)[0].strip()
        matched = False
        for prefix, fmt in ADSURGE_FORMAT_PREFIX:
            if base.startswith(prefix):
                if unit not in by_format[fmt]:
                    by_format[fmt].append(unit)
                matched = True
                break
        if not matched:
            unmatched.append('%s（ID：%s）' % (name, unit))
    return by_format, unmatched


# ==========================================================================
# 组装 placements JSON
# ==========================================================================

def build_config(parsed, csv_data):
    """组装最终 JSON，返回 (配置列表, 警告列表)。"""
    groups = []
    warnings = list(parsed.get('warnings', []))

    # 100 / 101 / 103 / 104：按 (渠道, 广告位名) 精确匹配输入里的 ID
    for (section, ad_name), group_id in sorted(SECTION_ADS.items(),
                                               key=lambda kv: kv[1]):
        unit = parsed['ads'].get(section, {}).get(ad_name)
        if not unit:
            warnings.append('缺少 %s 段的"%s"ID，对应的 %d 组已跳过'
                            % (section, ad_name, group_id))
            continue
        groups.append(make_group(group_id, [unit]))

    # 105 / 106 / 107 / 108：csv 是这四组的唯一数据来源，没有就直接跳过
    # —— 不能凭空编 ID 出来。105 / 106 按 Ad format 取全部 waterfall 分档，
    # 107 / 108 按 Ad unit + Ad format 精确取 bidding 广告位。
    if not csv_data['exists']:
        if parsed['package']:
            warnings.append('未找到广告配置 csv：%s —— 已跳过 105 / 106 / 107 / '
                            '108 组。请确认包名和文件名是否一致。'
                            % csv_data['path'])
        else:
            warnings.append('输入里没读到「包名」，无法定位 csv（%s%s<包名>.csv）'
                            ' —— 已跳过 105 / 106 / 107 / 108 组。'
                            % (CSV_DIR, os.sep))
    else:
        for group_id, fmt in CSV_GROUPS:
            units = csv_data['by_format'].get(fmt, [])
            if not units:
                warnings.append('csv 中没有 Ad format == %s 的广告位，%d 组已跳过'
                                % (fmt, group_id))
                continue
            groups.append(make_group(group_id, units))

        for group_id, unit_name, fmt in CSV_BIDDING_GROUPS:
            units = csv_data['by_unit'].get((unit_name.lower(), fmt), [])
            if not units:
                warnings.append('csv 中没有 Ad unit == %s 且 Ad format == %s 的'
                                '广告位，%d 组已跳过'
                                % (unit_name, fmt, group_id))
                continue
            groups.append(make_group(group_id, units))

    # csv 里出现但本次不用的格式，提示一下，避免漏配
    unused = sorted(set(csv_data['by_format'])
                    - {CSV_FORMAT_INTERSTITIAL, CSV_FORMAT_REWARDED})
    if unused:
        warnings.append('csv 中还有未使用的 Ad format：%s（本次只填 interstitial '
                        '和 rewarded）' % '、'.join(unused))

    # 输入里的 Adsurge 分档 ID 与 csv 对不上 —— 属于要提醒的问题
    adsurge_in_id = (parsed.get('sections', {}).get('adsurge', {}).get('应用ID') or '').strip()
    csv_app_id = (csv_data.get('app_id') or '').strip()
    if adsurge_in_id and csv_app_id and str(adsurge_in_id) != str(csv_app_id):
        warnings.append('Adsurge 应用ID 与 csv 的 APP ID 不一致：输入为 %s，csv 为 %s'
                        % (adsurge_in_id, csv_app_id))

    cross, unmatched = adsurge_input_ids(parsed.get('ads', {}))
    for fmt, ids in csv_data['by_format'].items():
        if fmt not in cross or not cross[fmt]:
            continue
        only_csv = [u for u in ids if u not in cross[fmt]]
        only_input = [u for u in cross[fmt] if u not in ids]
        if only_csv or only_input:
            warnings.append('Adsurge 段与 csv 的 %s 不一致：csv 多 %s；输入多 %s'
                            % (fmt, '、'.join(only_csv) or '无',
                               '、'.join(only_input) or '无'))
    if unmatched:
        warnings.append('Adsurge 段有 %d 个分档名无法归类，未参与核对：%s'
                        % (len(unmatched), '、'.join(unmatched[:5])
                           + ('……' if len(unmatched) > 5 else '')))

    return groups, warnings


def summary_lines(parsed, csv_data):
    """生成"已识别字段"摘要行，供控制台与 GUI 共用。"""
    def _cell(section, ad_name):
        """把广告位按"取到 / 没取到"标出来 —— 少了哪组一眼可见。"""
        unit = parsed['ads'].get(section, {}).get(ad_name, '')
        gid = SECTION_ADS.get((section, ad_name))
        if unit:
            return '%s → %d 组' % (unit, gid)
        return '(未取到，%d 组将缺失)' % gid

    adsurge_in_id = (parsed['sections']['adsurge'].get('应用ID', '') or '').strip()
    csv_app_id = (csv_data.get('app_id', '') or '').strip()
    if not adsurge_in_id and csv_app_id:
        adsurge_disp = '%s（来自 csv）' % csv_app_id
    elif adsurge_in_id and csv_app_id and str(adsurge_in_id).strip() != str(csv_app_id).strip():
        adsurge_disp = '%s（与 csv %s 不一致）' % (adsurge_in_id, csv_app_id)
    else:
        adsurge_disp = adsurge_in_id or '(空)'

    lines = [
        '=' * 60,
        '已识别字段',
        '=' * 60,
        '包名：%s' % (parsed['package'] or '(空)'),
        '链接：%s' % (parsed['link'] or '(空)'),
        '',
        'topon  应用ID：%s' % parsed['sections']['topon'].get('应用ID', '(空)'),
        'topon  App Key：%s' % parsed['sections']['topon'].get('App Key', '(空)'),
        'pangle 应用ID：%s' % parsed['sections']['pangle'].get('应用ID', '(空)'),
        'Adsurge 应用ID：%s' % adsurge_disp,
        'csv    APP ID：%s' % (csv_app_id or '(空)'),
        '',
        '-' * 60,
        '各组取值（100 / 101 / 103 / 104）',
        '-' * 60,
        'topon  外部插屏    %s' % _cell('topon', '外部插屏'),
        'topon  外部激励    %s' % _cell('topon', '外部激励'),
        'pangle 外部插屏    %s' % _cell('pangle', '外部插屏'),
        'pangle 外部激励    %s' % _cell('pangle', '外部激励'),
        '',
    ]
    for key, value in parsed['kv'].items():
        lines.append('%s：%s' % (key, value))

    lines += [
        '',
        '-' * 60,
        'Adsurge 段分档 ID（仅用于与 csv 交叉核对，不进 JSON）',
        '-' * 60,
    ]
    for name, unit in parsed['ads'].get('adsurge', {}).items():
        lines.append('%-16s %s' % (name, unit))

    lines += [
        '',
        '-' * 60,
        'csv：%s' % csv_data['path'],
        '-' * 60,
    ]
    if not csv_data['exists']:
        lines.append('文件不存在')
        return lines

    if csv_data.get('app_id'):
        name_info = ('（APP name：%s）' % csv_data['app_name']) if csv_data.get('app_name') else ''
        lines.append('APP ID：%s%s' % (csv_data['app_id'], name_info))
    lines.append('有效数据行：%d，Status：%s'
                 % (csv_data['rows'], '、'.join(csv_data['status']) or '(空)'))
    for fmt, units in csv_data['by_format'].items():
        lines.append('%-14s %2d 个：%s' % (fmt, len(units), '、'.join(units)))
    for (unit, fmt), units in csv_data['by_unit'].items():
        lines.append('%-30s %2d 个：%s'
                     % ('%s / %s' % (unit, fmt), len(units), '、'.join(units)))

    cross, unmatched = adsurge_input_ids(parsed['ads'])
    for fmt, ids in csv_data['by_format'].items():
        if fmt not in cross:
            continue
        only_csv = [u for u in ids if u not in cross[fmt]]
        only_input = [u for u in cross[fmt] if u not in ids]
        if only_csv or only_input:
            lines.append('核对 %s：csv 多 %s；输入多 %s'
                         % (fmt, '、'.join(only_csv) or '无',
                            '、'.join(only_input) or '无'))
    for name in unmatched:
        lines.append('未参与核对（分档名无法归类）：%s' % name)
    return lines


# ==========================================================================
# 对外入口
# ==========================================================================

def run_pipeline(text):
    """输入整段文本 → 解析 + 读 csv + 组装 JSON。GUI 与 CLI 共用。"""
    parsed = parse_config(text)
    csv_data = read_adsurge_csv(parsed['package'])
    groups, warnings = build_config(parsed, csv_data)
    return parsed, csv_data, groups, warnings


def csv_alert(parsed, csv_data, groups):
    """该有却没有的分组 → GUI 横幅的一句话提示。返回 '' 表示不用弹横幅。

    八组里少任何一组都是真丢数据：100/101/103/104 来自输入（广告位名或段落
    没对上），105/106/107/108 只来自 csv。都升级成横幅，跟"csv 比输入多几个
    广告位"这类日常提醒区分开 —— 那种留在「警告」页签里就够了。
    """
    have = {g['id'] for g in groups}
    parts = []

    miss_in = sorted(gid for gid in SECTION_ADS.values() if gid not in have)
    if miss_in:
        names = sorted({name for (sec, name), gid in SECTION_ADS.items()
                        if gid in miss_in})
        where = sorted({'%s 段' % sec for (sec, _), gid in SECTION_ADS.items()
                        if gid in miss_in})
        parts.append('输入里没取到%s的「%s」，%s 组已跳过'
                     % ('、'.join(where), '、'.join(names),
                        '、'.join(str(g) for g in miss_in)))

    if not csv_data['exists']:
        if parsed['package']:
            parts.append('找不到广告配置 csv：%s' % csv_data['path'])
        else:
            parts.append('没读到「包名」，无法定位 %s%s<包名>.csv'
                         % (CSV_DIR, os.sep))
    else:
        miss_csv = [(gid, fmt) for gid, fmt in CSV_GROUPS if gid not in have]
        if miss_csv:
            parts.append('csv 里没有 %s 格式的广告位，%s 组已跳过'
                         % ('、'.join(fmt for _, fmt in miss_csv),
                            '、'.join(str(gid) for gid, _ in miss_csv)))
        miss_bid = [(gid, unit, fmt) for gid, unit, fmt in CSV_BIDDING_GROUPS
                    if gid not in have]
        if miss_bid:
            parts.append('csv 里没有 bidding 广告位（%s），%s 组已跳过'
                         % ('、'.join('%s / %s' % (unit, fmt)
                                     for _, unit, fmt in miss_bid),
                            '、'.join(str(gid) for gid, _, _ in miss_bid)))

    return '；'.join(parts) if parts else ''


def check_pangle_missing(parsed):
    """检查 pangle 广告参数是否缺失，返回错误提示字符串（完整则返回 ''）。"""
    pangle_sec = parsed.get('sections', {}).get('pangle', {})
    pangle_ads = parsed.get('ads', {}).get('pangle', {})

    missing = []
    if not (pangle_sec.get('应用ID') or '').strip():
        missing.append('应用ID')
    if not (pangle_ads.get('外部插屏') or '').strip():
        missing.append('外部插屏')
    if not (pangle_ads.get('外部激励') or '').strip():
        missing.append('外部激励')

    if not missing:
        return ''
    if len(missing) == 3:
        return '未填写 Pangle 广告参数（缺少 pangle 段的应用ID、外部插屏、外部激励）！'
    return 'Pangle 广告参数不完整，缺少：%s！' % '、'.join(missing)


def ov_pipeline(text):
    """与 mi_pipeline / dkj_pipeline 同一形状，供 GUI 统一驱动。

    返回 {'panes': [...], 'warnings': [...], 'package': str,
          'alert': str, 'notice': str, 'error_popup': str}，第一个页签即"主 JSON"
    （复制/保存默认针对它）。
    alert 非空时 GUI 弹醒目横幅（缺 csv 这类），notice 是横幅第二行的补充。
    error_popup 非空时 GUI 弹出错误提示框。
    """
    parsed, csv_data, groups, warnings = run_pipeline(text)

    pangle_err = check_pangle_missing(parsed)
    if pangle_err and pangle_err not in warnings:
        warnings.insert(0, pangle_err)

    alert = csv_alert(parsed, csv_data, groups)
    if pangle_err and not alert:
        alert = pangle_err
    notice = ''
    if alert:
        have = {g['id'] for g in groups}
        csv_ids = ([gid for gid, _ in CSV_GROUPS]
                   + [gid for gid, _, _ in CSV_BIDDING_GROUPS])
        if any(gid not in have for gid in csv_ids):
            notice = ('105 / 106 / 107 / 108 只从 csv 取值（105 / 106 按 Ad '
                      'format，107 / 108 按 Ad unit + Ad format），没有对应'
                      '数据就只能输出其余分组')
        if any(gid not in have for gid in SECTION_ADS.values()):
            tips = ('广告位名要写「%s」，且放在对应渠道段里 —— 名单独一行、'
                    '下一行「ID：xxx」，或写成「%s：xxx」'
                    % ('」「'.join(SECTION_AD_NAMES), SECTION_AD_NAMES[0]))
            notice = tips if not notice else notice + '；另外 ' + tips

    return {
        'panes': [
            ('最终 JSON', json.dumps(groups, ensure_ascii=False, indent=4)),
            ('已识别字段', '\n'.join(summary_lines(parsed, csv_data))),
            ('警告', '\n\n'.join('%d. %s' % (i, m)
                                 for i, m in enumerate(warnings, 1))
             if warnings else '无'),
        ],
        'warnings': warnings,
        'package': parsed['package'],
        'csv_app_id': csv_data.get('app_id', ''),
        'csv_app_name': csv_data.get('app_name', ''),
        'alert': alert,
        'notice': notice,
        'error_popup': pangle_err,
    }
